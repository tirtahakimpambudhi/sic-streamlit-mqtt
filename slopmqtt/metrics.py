"""Perhitungan analitik: padanan `backend/analytics/services.py`, tetapi sumbernya Store hasil rekaman MQTT.

Bentuk keluaran (kunci berbahasa Indonesia) sengaja sama dengan respons API backend supaya mudah
dibandingkan dengan halaman Analisis di frontend.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Optional, Sequence

from .fmt import WIB, label_id, to_wib, today_wib
from .store import Device, Incident, Store

MAX_RANGE_DAYS = 90


class FilterError(ValueError):
    """Filter tidak valid; pesan sudah berbahasa Indonesia dan aman ditampilkan."""


@dataclass(frozen=True)
class Filters:
    start: date
    end: date
    device_ids: tuple[str, ...] = ()

    def validate(self) -> "Filters":
        if self.start > self.end:
            raise FilterError("Tanggal mulai tidak boleh melebihi tanggal akhir.")
        if (self.end - self.start).days > MAX_RANGE_DAYS:
            raise FilterError("Rentang tanggal maksimal 90 hari.")
        return self

    @property
    def start_ts(self) -> float:
        return datetime.combine(self.start, time.min, tzinfo=WIB).timestamp()

    @property
    def end_ts(self) -> float:  # eksklusif: tengah malam WIB setelah tanggal akhir
        return datetime.combine(self.end + timedelta(days=1), time.min, tzinfo=WIB).timestamp()


@dataclass
class Analysis:
    summary: dict
    daily: list[dict]
    hourly: list[dict]
    recent: list[Incident]
    devices: list[Device]
    detection: dict


def _median(values: Sequence[float]) -> Optional[float]:
    return round(statistics.median(values), 1) if values else None


def _selected(devices: list[Device], device_ids: Sequence[str]) -> list[Device]:
    return [d for d in devices if d.device_id in device_ids] if device_ids else devices


def compute_summary(devices: list[Device], incidents: list[Incident]) -> dict:
    total = len(incidents)
    terbuka = sum(1 for i in incidents if not i.is_resolved)
    persen = round((total - terbuka) / total * 100, 1) if total else 0.0
    handling = [i.handling_minutes for i in incidents if i.handling_minutes is not None]

    per_device: dict[str, dict] = {
        d.device_id: {"alert": 0, "terbuka": 0, "handling": [], "hours": [0] * 24} for d in devices
    }
    for i in incidents:
        st = per_device.get(i.device_id)
        if st is None:
            continue
        st["alert"] += 1
        st["terbuka"] += 0 if i.is_resolved else 1
        if i.handling_minutes is not None:
            st["handling"].append(i.handling_minutes)
        st["hours"][to_wib(i.created_at).hour] += 1

    per_lokasi = []
    for d in devices:
        st = per_device[d.device_id]
        peak = max(st["hours"])
        per_lokasi.append({
            "device_id": d.device_id,
            "lokasi": d.name,
            "koordinat": d.koordinat,
            "alert": st["alert"],
            "terbuka": st["terbuka"],
            "median_penanganan_menit": _median(st["handling"]),
            "jam_puncak": st["hours"].index(peak) if peak > 0 else None,
        })
    return {
        "total_alert": total,
        "alert_terbuka": terbuka,
        "persen_selesai": persen,
        "median_waktu_penanganan_menit": _median(handling),
        "perangkat_online": sum(1 for d in devices if d.is_online),
        "perangkat_total": len(devices),
        "per_lokasi": per_lokasi,
    }


def compute_daily(devices: list[Device], incidents: list[Incident], start: date, end: date) -> list[dict]:
    grid: dict[tuple[str, str], dict] = {}
    day = start
    while day <= end:
        key = day.isoformat()
        for d in devices:
            grid[(key, d.device_id)] = {"tanggal": key, "lokasi": d.name, "alert": 0}
        day += timedelta(days=1)
    for i in incidents:
        cell = grid.get((to_wib(i.created_at).date().isoformat(), i.device_id))
        if cell:
            cell["alert"] += 1
    return list(grid.values())


def compute_hourly(devices: list[Device], incidents: list[Incident]) -> list[dict]:
    grid = {(h, d.device_id): {"jam": h, "lokasi": d.name, "alert": 0} for h in range(24) for d in devices}
    for i in incidents:
        cell = grid.get((to_wib(i.created_at).hour, i.device_id))
        if cell:
            cell["alert"] += 1
    return list(grid.values())


def compute_detection(stats: dict) -> dict:
    """Analisis topik `<prefix>/hasil`: komposisi label, keyakinan model, dan kendaraan per jam WIB.

    Satuannya sampel (pesan hasil yang tersimpan), bukan detik: label/alarm yang berubah selalu tersimpan,
    sisanya satu sampel per HASIL_MIN_INTERVAL_SECONDS.
    """
    total = stats["total"]
    n, veh = total["n"], total["veh"]
    per_label = [
        {
            "label": r["label"], "nama": label_id(r["label"]), "sampel": r["n"],
            "persen": round(r["n"] / n * 100, 1) if n else 0.0,
            "rata_skor": r["avg_score"], "skor_min": r["min_score"], "skor_maks": r["max_score"],
            "alarm": r["alarm"],
        }
        for r in stats["labels"]
    ]
    vehicle = [r for r in per_label if r["label"] != "unknown" and r["rata_skor"] is not None]
    veh_n = sum(r["sampel"] for r in vehicle)
    return {
        "total_sampel": n,
        "sampel_kendaraan": veh,
        "persen_kendaraan": round(veh / n * 100, 1) if n else 0.0,
        "rata_skor_kendaraan": (sum(r["rata_skor"] * r["sampel"] for r in vehicle) / veh_n) if veh_n else None,
        "sampel_alarm": total["alarm"],
        "durasi_maks_detik": total["durasi_max"],
        "label_dominan": vehicle[0]["label"] if vehicle else None,
        "per_label": per_label,
        "jam_kendaraan": [{"jam": r["jam"], "label": r["label"], "sampel": r["n"]} for r in stats["hours"]],
    }


def analyze(store: Store, filters: Filters, now: Optional[float] = None) -> Analysis:
    filters.validate()
    all_devices = store.devices(now)
    devices = _selected(all_devices, filters.device_ids)
    incidents = store.incidents_between(filters.start_ts, filters.end_ts, filters.device_ids)
    # Alert terbaru: seluruh riwayat (bukan hanya rentang tanggal), difilter perangkat, maks. 50 — sama dengan frontend.
    return Analysis(
        summary=compute_summary(devices, incidents),
        daily=compute_daily(devices, incidents, filters.start, filters.end),
        hourly=compute_hourly(devices, incidents),
        recent=store.recent_incidents(filters.device_ids, 50),
        devices=all_devices,
        detection=compute_detection(store.detection_stats(filters.start_ts, filters.end_ts, filters.device_ids)),
    )


__all__ = ["Filters", "FilterError", "Analysis", "analyze", "today_wib", "MAX_RANGE_DAYS"]
