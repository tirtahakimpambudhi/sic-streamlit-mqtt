"""Penyimpanan insiden hasil rekaman MQTT (SQLite, stdlib).

Pesan MQTT dari ESP32 tidak di-retain broker, jadi riwayat hanya ada selama dashboard berjalan. Insiden
direkam ke SQLite agar tidak hilang saat dashboard dimulai ulang. Aturan penggabungan alert meniru backend
(`AlertLog`): alert berulang dari unit yang sama digabung menjadi satu insiden selama alarm belum dilepas dan
jeda antar-alert <= ALERT_MERGE_WINDOW_SECONDS.

Padanan "selesai": di aplikasi web, status selesai diisi petugas lewat REST API (tidak ada di MQTT). Di sini
insiden dianggap selesai saat perangkat melaporkan alarm dilepas (`isObjectDetected` kembali false).
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS devices (
    device_id  TEXT PRIMARY KEY,
    name       TEXT,
    latitude   REAL,
    longitude  REAL,
    first_seen REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS incidents (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id        TEXT NOT NULL,
    unit_id          INTEGER NOT NULL,
    event_name       TEXT NOT NULL DEFAULT '',
    alert_type       TEXT NOT NULL DEFAULT '',
    message          TEXT NOT NULL DEFAULT '',
    distance_cm      REAL,
    occurrences      INTEGER NOT NULL DEFAULT 1,
    created_at       REAL NOT NULL,
    last_occurred_at REAL NOT NULL,
    released_at      REAL,
    label            TEXT,
    score            REAL,
    durasi           REAL
);
CREATE INDEX IF NOT EXISTS idx_incidents_created ON incidents (created_at);
CREATE INDEX IF NOT EXISTS idx_incidents_unit ON incidents (device_id, unit_id, released_at);
CREATE TABLE IF NOT EXISTS detections (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id  TEXT NOT NULL,
    ts         REAL NOT NULL,
    label      TEXT NOT NULL DEFAULT '',
    score      REAL,
    kendaraan  INTEGER NOT NULL DEFAULT 0,
    terdeteksi INTEGER NOT NULL DEFAULT 0,
    alarm      INTEGER NOT NULL DEFAULT 0,
    durasi     REAL,
    p_car      REAL,
    p_motor    REAL,
    p_unknown  REAL
);
CREATE INDEX IF NOT EXISTS idx_detections_ts ON detections (ts);
"""


@dataclass(frozen=True)
class Device:
    device_id: str
    name: str
    latitude: Optional[float]
    longitude: Optional[float]
    last_seen: Optional[float]
    is_online: bool

    @property
    def koordinat(self) -> str:
        if self.latitude is None or self.longitude is None:
            return "-"
        return f"{self.latitude:.5f}, {self.longitude:.5f}"


@dataclass(frozen=True)
class Incident:
    id: int
    device_id: str
    unit_id: int
    event_name: str
    alert_type: str
    message: str
    distance_cm: Optional[float]
    occurrences: int
    created_at: float
    last_occurred_at: float
    released_at: Optional[float]
    label: str = ""  # hasil klasifikasi saat alarm (car / motorcycle)
    score: Optional[float] = None
    durasi: Optional[float] = None

    @property
    def is_resolved(self) -> bool:
        return self.released_at is not None

    @property
    def handling_minutes(self) -> Optional[float]:
        if self.released_at is None:
            return None
        return max(0.0, (self.released_at - self.created_at) / 60.0)


class Store:
    def __init__(
        self,
        db_path: str = ":memory:",
        *,
        merge_window_seconds: int = 300,
        online_window_seconds: int = 20,
        retention_days: int = 180,
        devices_file: str = "",
        hasil_interval_seconds: int = 10,
    ):
        self.merge_window_seconds = merge_window_seconds
        self.online_window_seconds = online_window_seconds
        self.retention_days = retention_days
        self._devices_file = devices_file
        self.hasil_interval_seconds = hasil_interval_seconds
        self._hasil_state: dict[str, tuple] = {}
        self._latest_result: dict[str, dict] = {}
        self._overrides_cache: tuple = (None, {})
        self._lock = threading.RLock()
        self._last_seen: dict[str, float] = {}
        self._last_prune = 0.0

        persistent = db_path != ":memory:"
        if persistent:
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None -> autocommit; transaksi eksplisit lewat _tx().
        self._db = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        if persistent:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.executescript(SCHEMA)
        self._migrate()
        self._db.execute(
            "INSERT OR IGNORE INTO meta (key, value) VALUES ('recording_since', ?)", (repr(time.time()),)
        )

    # ---- util ------------------------------------------------------------------------------
    @contextmanager
    def _tx(self):
        with self._lock:
            self._db.execute("BEGIN")
            try:
                yield self._db
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def _rows(self, sql: str, params: Sequence = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, params).fetchall()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _migrate(self) -> None:
        """Database lama (sebelum kolom hasil klasifikasi) ditambah kolomnya tanpa kehilangan data."""
        cols = {r["name"] for r in self._db.execute("PRAGMA table_info(incidents)").fetchall()}
        for name, typ in (("label", "TEXT"), ("score", "REAL"), ("durasi", "REAL")):
            if name not in cols:
                self._db.execute(f"ALTER TABLE incidents ADD COLUMN {name} {typ}")

    # ---- penulisan (dipanggil dari thread MQTT) ------------------------------------------------
    def _ensure_device(self, device_id: str, now: float) -> None:
        self._db.execute("INSERT OR IGNORE INTO devices (device_id, first_seen) VALUES (?, ?)", (device_id, now))

    def touch(self, device_id: str, now: float) -> None:
        """Perangkat terlihat aktif (telemetry/alert/status masuk)."""
        with self._lock:
            if device_id not in self._last_seen:
                self._ensure_device(device_id, now)
            self._last_seen[device_id] = now

    def register_device(
        self,
        device_id: str,
        *,
        name: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        now: Optional[float] = None,
    ) -> None:
        with self._tx() as db:
            self._ensure_device(device_id, now if now is not None else time.time())
            db.execute(
                "UPDATE devices SET name = COALESCE(?, name), latitude = COALESCE(?, latitude), "
                "longitude = COALESCE(?, longitude) WHERE device_id = ?",
                (name, latitude, longitude, device_id),
            )

    def record_alert(
        self,
        device_id: str,
        unit_id: int,
        *,
        now: float,
        event_name: str = "object_detected",
        alert_type: str = "warning",
        message: str = "",
        distance_cm: Optional[float] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        label: Optional[str] = None,
        score: Optional[float] = None,
        durasi: Optional[float] = None,
    ) -> tuple[int, bool]:
        """Simpan alert. Mengembalikan (id_insiden, digabung_ke_insiden_terbuka)."""
        with self._tx() as db:
            self._ensure_device(device_id, now)
            self._last_seen[device_id] = now
            if latitude is not None and longitude is not None:
                db.execute(
                    "UPDATE devices SET latitude = ?, longitude = ? WHERE device_id = ?",
                    (latitude, longitude, device_id),
                )
            open_row = db.execute(
                "SELECT id FROM incidents WHERE device_id = ? AND unit_id = ? AND released_at IS NULL "
                "AND last_occurred_at >= ? ORDER BY last_occurred_at DESC LIMIT 1",
                (device_id, unit_id, now - self.merge_window_seconds),
            ).fetchone()
            if open_row:
                db.execute(
                    "UPDATE incidents SET occurrences = occurrences + 1, last_occurred_at = ?, "
                    "distance_cm = COALESCE(?, distance_cm), label = COALESCE(?, label), "
                    "score = COALESCE(?, score), durasi = COALESCE(?, durasi) WHERE id = ?",
                    (now, distance_cm, label, score, durasi, open_row["id"]),
                )
                incident_id, merged = open_row["id"], True
            else:
                cur = db.execute(
                    "INSERT INTO incidents (device_id, unit_id, event_name, alert_type, message, distance_cm, "
                    "occurrences, created_at, last_occurred_at, label, score, durasi) "
                    "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)",
                    (device_id, unit_id, event_name, alert_type, message[:255], distance_cm, now, now,
                     label, score, durasi),
                )
                incident_id, merged = cur.lastrowid, False
        self._maybe_prune(now)
        return incident_id, merged

    def insert_incident(
        self,
        device_id: str,
        unit_id: int,
        created_at: float,
        *,
        last_occurred_at: Optional[float] = None,
        released_at: Optional[float] = None,
        occurrences: int = 1,
        event_name: str = "object_detected",
        alert_type: str = "warning",
        message: str = "",
        distance_cm: Optional[float] = None,
    ) -> int:
        """Sisipkan insiden apa adanya (dipakai skrip demo)."""
        with self._tx() as db:
            self._ensure_device(device_id, created_at)
            cur = db.execute(
                "INSERT INTO incidents (device_id, unit_id, event_name, alert_type, message, distance_cm, "
                "occurrences, created_at, last_occurred_at, released_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    device_id, unit_id, event_name, alert_type, message, distance_cm, occurrences,
                    created_at, last_occurred_at if last_occurred_at is not None else created_at, released_at,
                ),
            )
            return cur.lastrowid

    def record_hasil(self, device_id: str, now: float, data: dict) -> dict:
        """Catat satu pesan `<prefix>/hasil`. Selalu diingat sebagai hasil terakhir; baris ke SQLite hanya bila
        label/alarm berubah atau sudah lewat `hasil_interval_seconds` (pesan datang ~tiap 2 dtk)."""
        label = str(data.get("label") or "unknown")
        raw_scores = data.get("scores") if isinstance(data.get("scores"), dict) else {}
        scores = {str(k): float(v) for k, v in raw_scores.items() if _num(v) is not None}
        result = {
            "ts": now, "label": label, "score": _num(data.get("score")),
            "kendaraan": bool(data.get("kendaraan")), "terdeteksi": bool(data.get("terdeteksi")),
            "alarm": bool(data.get("alarm")), "durasi": _num(data.get("durasi")), "scores": scores,
        }
        with self._lock:
            self._latest_result[device_id] = result
            prev = self._hasil_state.get(device_id)
            key = (label, result["alarm"])
            if prev is None or prev[1] != key or now - prev[0] >= self.hasil_interval_seconds:
                self._hasil_state[device_id] = (now, key)
                self._db.execute(
                    "INSERT INTO detections (device_id, ts, label, score, kendaraan, terdeteksi, alarm, durasi, "
                    "p_car, p_motor, p_unknown) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        device_id, now, label, result["score"], int(result["kendaraan"]), int(result["terdeteksi"]),
                        int(result["alarm"]), result["durasi"], scores.get("car"), scores.get("motorcycle"),
                        scores.get("unknown"),
                    ),
                )
        return result

    def latest_result(self, device_id: str) -> Optional[dict]:
        with self._lock:
            res = self._latest_result.get(device_id)
            return dict(res) if res else None

    def annotate_open(self, device_id: str, unit_id: int, label: str, score: Optional[float], durasi: Optional[float]) -> int:
        """Tempelkan hasil klasifikasi terbaru ke insiden yang masih terbuka (urutan pesan alarm/hasil bebas)."""
        with self._lock:
            cur = self._db.execute(
                "UPDATE incidents SET label = ?, score = ?, durasi = COALESCE(?, durasi) "
                "WHERE device_id = ? AND unit_id = ? AND released_at IS NULL",
                (label, score, durasi, device_id, unit_id),
            )
            return cur.rowcount

    def release_unit(self, device_id: str, unit_id: int, now: float) -> int:
        """Alarm unit dilepas di perangkat: semua insiden terbukanya selesai. Idempoten."""
        with self._lock:
            cur = self._db.execute(
                "UPDATE incidents SET released_at = ? WHERE device_id = ? AND unit_id = ? AND released_at IS NULL",
                (now, device_id, unit_id),
            )
            return cur.rowcount

    def prune(self, retention_days: Optional[int] = None, now: Optional[float] = None) -> int:
        days = self.retention_days if retention_days is None else retention_days
        now = time.time() if now is None else now
        with self._lock:
            self._db.execute("DELETE FROM detections WHERE ts < ?", (now - days * 86400,))
            cur = self._db.execute("DELETE FROM incidents WHERE created_at < ?", (now - days * 86400,))
            return cur.rowcount

    def _maybe_prune(self, now: float) -> None:
        if now - self._last_prune > 86400:
            self._last_prune = now
            self.prune(now=now)

    # ---- pembacaan -------------------------------------------------------------------------
    def _load_overrides(self) -> dict:
        """devices.json: {"<device_id>": {"name": "...", "latitude": -7.8, "longitude": 110.4}}"""
        path = self._devices_file
        if not path:
            return {}
        try:
            mtime = os.stat(path).st_mtime
        except OSError:
            self._overrides_cache = (None, {})
            return {}
        if self._overrides_cache[0] == mtime:
            return self._overrides_cache[1]
        try:
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
            data = {str(k): v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}
        except (OSError, ValueError):
            logger.warning("devices.json tidak valid, diabaikan: %s", path)
            data = {}
        self._overrides_cache = (mtime, data)
        return data

    def devices(self, now: Optional[float] = None) -> list[Device]:
        now = time.time() if now is None else now
        overrides = self._load_overrides()
        rows = {r["device_id"]: r for r in self._rows("SELECT device_id, name, latitude, longitude FROM devices")}
        out = []
        for device_id in set(rows) | set(overrides):
            row, ov = rows.get(device_id), overrides.get(device_id, {})
            name = ov.get("name") or (row["name"] if row and row["name"] else None) or f"Perangkat {device_id[:8]}"
            lat = ov.get("latitude", row["latitude"] if row else None)
            lon = ov.get("longitude", row["longitude"] if row else None)
            seen = self._last_seen.get(device_id)
            online = seen is not None and now - seen <= self.online_window_seconds
            out.append(Device(device_id, str(name), _num(lat), _num(lon), seen, online))
        return sorted(out, key=lambda d: (d.name.casefold(), d.device_id))

    def incidents_between(
        self, start_ts: float, end_ts: float, device_ids: Optional[Iterable[str]] = None
    ) -> list[Incident]:
        sql, params = _with_devices(
            "SELECT * FROM incidents WHERE created_at >= ? AND created_at < ?", [start_ts, end_ts], device_ids
        )
        return [_incident(r) for r in self._rows(sql + " ORDER BY created_at", params)]

    def recent_incidents(self, device_ids: Optional[Iterable[str]] = None, limit: int = 50) -> list[Incident]:
        sql, params = _with_devices("SELECT * FROM incidents WHERE 1=1", [], device_ids)
        return [_incident(r) for r in self._rows(sql + " ORDER BY last_occurred_at DESC LIMIT ?", params + [limit])]

    def detection_stats(self, start_ts: float, end_ts: float, device_ids: Optional[Iterable[str]] = None) -> dict:
        """Agregat sampel topik hasil dalam rentang waktu (dihitung di SQL; tabelnya bisa besar)."""

        def q(select: str, tail: str = "") -> list[dict]:
            sql, params = _with_devices(
                f"SELECT {select} FROM detections WHERE ts >= ? AND ts < ?", [start_ts, end_ts], device_ids
            )
            return [dict(r) for r in self._rows(sql + tail, params)]

        total = q(
            "COUNT(*) AS n, COALESCE(SUM(label != 'unknown'), 0) AS veh, COALESCE(SUM(alarm), 0) AS alarm, "
            "MAX(durasi) AS durasi_max"
        )[0]
        labels = q(
            "label, COUNT(*) AS n, AVG(score) AS avg_score, MIN(score) AS min_score, MAX(score) AS max_score, "
            "COALESCE(SUM(alarm), 0) AS alarm",
            " GROUP BY label ORDER BY n DESC",
        )
        hours = q(  # +25200 detik = WIB (UTC+7)
            "CAST(strftime('%H', ts + 25200, 'unixepoch') AS INTEGER) AS jam, label, COUNT(*) AS n",
            " AND label != 'unknown' GROUP BY jam, label",
        )
        return {"total": total, "labels": labels, "hours": hours}

    def set_recording_since(self, ts: float) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('recording_since', ?)", (repr(ts),))

    def recording_since(self) -> float:
        rows = self._rows("SELECT value FROM meta WHERE key = 'recording_since'")
        return float(rows[0]["value"]) if rows else time.time()

    def incident_count(self) -> int:
        return self._rows("SELECT COUNT(*) AS n FROM incidents")[0]["n"]


def _num(value) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _with_devices(sql: str, params: list, device_ids: Optional[Iterable[str]]) -> tuple[str, list]:
    ids = [d for d in (device_ids or []) if d]
    if ids:
        sql += " AND device_id IN (%s)" % ",".join("?" * len(ids))
        params = params + ids
    return sql, params


def _incident(r: sqlite3.Row) -> Incident:
    return Incident(
        id=r["id"], device_id=r["device_id"], unit_id=r["unit_id"], event_name=r["event_name"],
        alert_type=r["alert_type"], message=r["message"], distance_cm=r["distance_cm"],
        occurrences=r["occurrences"], created_at=r["created_at"], last_occurred_at=r["last_occurred_at"],
        released_at=r["released_at"], label=r["label"] or "", score=r["score"], durasi=r["durasi"],
    )
