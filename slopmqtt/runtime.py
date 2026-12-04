"""Satu runtime per proses: Store + Collector + PhotoStore. Dibungkus st.cache_resource di app.py."""
from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

from .collector import Collector
from .config import Settings
from .photos import PhotoStore
from .store import Store

logger = logging.getLogger(__name__)
_REGISTRY_ATTR = "_slop_mqtt_runtime"  # disimpan di modul sys agar selamat dari reload modul oleh Streamlit


@dataclass
class Runtime:
    settings: Settings
    store: Store
    collector: Collector
    photos: PhotoStore

    def stop(self) -> None:
        self.collector.stop()
        self.store.close()


def build_runtime(settings: Settings) -> Runtime:
    # Hot-reload bisa membuat runtime kedua; hentikan yang lama agar pesan tidak terekam dobel.
    previous = getattr(sys, _REGISTRY_ATTR, None)
    if previous is not None:
        try:
            previous.stop()
        except Exception:  # noqa: BLE001
            logger.exception("Gagal menghentikan runtime sebelumnya")

    store = Store(
        settings.db_path,
        merge_window_seconds=settings.merge_window_seconds,
        online_window_seconds=settings.online_window_seconds,
        retention_days=settings.retention_days,
        devices_file=settings.devices_file,
        hasil_interval_seconds=settings.hasil_interval,
    )
    store.prune()
    photos = PhotoStore(settings.photo_dir, settings.photo_keep, settings.photo_min_interval)
    collector = Collector(store, settings, photos)
    try:
        collector.start()
    except ImportError:
        collector.status.last_error = "Paket paho-mqtt belum terpasang (pip install -r requirements.txt)"
    except Exception as exc:  # noqa: BLE001
        logger.exception("MQTT gagal dimulai")
        collector.status.last_error = f"MQTT gagal dimulai: {exc}"
    runtime = Runtime(settings, store, collector, photos)
    setattr(sys, _REGISTRY_ATTR, runtime)
    return runtime
