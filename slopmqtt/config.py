"""Pengaturan dari environment variable atau file .env (lihat .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEMORY_DB = ":memory:"


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:  # python-dotenv opsional; variabel environment tetap dibaca
        return
    load_dotenv(ROOT / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    return default if value is None else value.strip().lower() in {"1", "true", "yes", "on"}


def _path(value: str) -> str:
    """Path relatif dihitung dari root project, bukan dari folder tempat streamlit dijalankan."""
    if not value or value == MEMORY_DB:
        return value
    p = Path(value).expanduser()
    return str(p if p.is_absolute() else (ROOT / p).resolve())


@dataclass(frozen=True)
class Settings:
    mqtt_host: str
    mqtt_port: int
    mqtt_username: str
    mqtt_password: str
    mqtt_tls: bool
    mqtt_keepalive: int
    topic_prefix: str
    db_path: str  # ":memory:" = tanpa penyimpanan (riwayat hilang saat dashboard dimatikan)
    devices_file: str
    merge_window_seconds: int  # sama dengan ALERT_MERGE_WINDOW_SECONDS di backend
    online_window_seconds: int  # sama dengan DEVICE_ONLINE_WINDOW_SECONDS di backend
    refresh_seconds: int  # 0 = tanpa auto-refresh
    retention_days: int
    device_id: str  # id perangkat tunggal (topik parkir/* tidak memuat id perangkat)
    photo_dir: str  # "" = foto hanya di memori
    photo_keep: int
    photo_min_interval: int
    hasil_interval: int  # jeda minimal antar-sampel topik hasil yang disimpan (label/alarm berubah selalu disimpan)

    @property
    def broker_label(self) -> str:
        return f"{self.mqtt_host}:{self.mqtt_port}"

    @property
    def persistent(self) -> bool:
        return self.db_path != MEMORY_DB


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    _load_dotenv()
    return Settings(
        mqtt_host=os.environ.get("MQTT_BROKER_HOST", "localhost"),
        mqtt_port=_int("MQTT_BROKER_PORT", 1883),
        mqtt_username=os.environ.get("MQTT_USERNAME", ""),
        mqtt_password=os.environ.get("MQTT_PASSWORD", ""),
        mqtt_tls=_bool("MQTT_TLS", False),
        mqtt_keepalive=_int("MQTT_KEEPALIVE_SECONDS", 30),
        topic_prefix=os.environ.get("MQTT_TOPIC_PREFIX", "parkir").strip("/") or "parkir",
        db_path=_path(os.environ.get("DATA_DB_PATH", "data/mqtt_analysis.sqlite3")),
        devices_file=_path(os.environ.get("DEVICES_FILE", "devices.json")),
        merge_window_seconds=_int("ALERT_MERGE_WINDOW_SECONDS", 300),
        online_window_seconds=_int("DEVICE_ONLINE_WINDOW_SECONDS", 20),
        refresh_seconds=_int("REFRESH_SECONDS", 10),
        retention_days=_int("RETENTION_DAYS", 180),
        device_id=os.environ.get("MQTT_DEVICE_ID", "esp32cam-parkir").strip() or "esp32cam-parkir",
        photo_dir=_path(os.environ.get("PHOTO_DIR", "data/foto")),
        photo_keep=_int("PHOTO_KEEP", 100),
        photo_min_interval=_int("PHOTO_MIN_INTERVAL_SECONDS", 10),
        hasil_interval=_int("HASIL_MIN_INTERVAL_SECONDS", 10),
    )
