"""Pelanggan MQTT: membaca pesan ESP32-CAM (Parkir Liar) langsung dari broker dan merekamnya ke Store.

Topik (prefix default `parkir`, ubah lewat MQTT_TOPIC_PREFIX):
    <prefix>/alarm   JSON {"alarm": true|false, "pesan": "..."}; dikirim saat alarm berubah. alarm=true dicatat
                     sebagai insiden, alarm=false melepas (menyelesaikan) insiden terbuka
    <prefix>/hasil   JSON hasil klasifikasi tiap ~2 dtk; dipakai untuk status online dan deteksi alarm dilepas
    <prefix>/foto    JPEG biner, dikirim saat mobil/motor terdeteksi; disimpan ke PhotoStore

Satu perangkat (ESP32-CAM) = satu device_id (MQTT_DEVICE_ID), satu unit (unit 0). Pesan tidak memuat id
perangkat karena topiknya tidak memakai `iot/<DEVICE_ID>/`.

Dashboard hanya MEMBACA: tidak pernah mempublikasikan perintah ke perangkat.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

from .config import Settings
from .photos import PhotoStore
from .store import Store

logger = logging.getLogger(__name__)

UNIT_ID = 0
DEFAULT_DEVICE_ID = "esp32cam-parkir"


def _handle_alarm(store: Store, device_id: str, data: dict, now: float, retained: bool) -> None:
    alarm = data.get("alarm")
    if alarm is True:
        if retained:  # pesan retained = kejadian lama yang dikirim ulang broker; jangan dicatat dobel
            return
        last = store.latest_result(device_id)  # apa yang terdeteksi saat alarm menyala
        fresh = last if last and last["label"] != "unknown" and now - last["ts"] <= 30 else None
        store.record_alert(
            device_id,
            UNIT_ID,
            now=now,
            event_name="parkir_liar",
            alert_type="alarm",
            message=str(data.get("pesan", "Terdapat Parkir Liar")),
            label=fresh["label"] if fresh else None,
            score=fresh["score"] if fresh else None,
            durasi=fresh["durasi"] if fresh else None,
        )
    elif alarm is False:
        store.release_unit(device_id, UNIT_ID, now)  # idempoten


def _handle_hasil(store: Store, device_id: str, data: dict, now: float, retained: bool) -> None:
    if retained:
        return
    store.touch(device_id, now)
    res = store.record_hasil(device_id, now, data)
    if data.get("alarm") is True:
        # Alarm menyala: tempelkan label/skor/durasi terbaru ke insiden terbuka (pesan alarm bisa tiba lebih dulu).
        if res["label"] != "unknown":
            store.annotate_open(device_id, UNIT_ID, res["label"], res["score"], res["durasi"])
    # False eksplisit = alarm sudah dilepas (jaring pengaman bila pesan <prefix>/alarm terlewat).
    elif data.get("alarm") is False:
        store.release_unit(device_id, UNIT_ID, now)


HANDLERS: dict[str, Callable[[Store, str, dict, float, bool], None]] = {
    "alarm": _handle_alarm,
    "hasil": _handle_hasil,
}


def handle_message(
    store: Store,
    prefix: str,
    topic: str,
    payload: bytes,
    now: Optional[float] = None,
    *,
    device_id: str = DEFAULT_DEVICE_ID,
    retained: bool = False,
    photos: Optional[PhotoStore] = None,
) -> Optional[str]:
    """Proses satu pesan. Mengembalikan jenis pesan yang ditangani, None bila topik diabaikan.

    Melempar ValueError/UnicodeDecodeError bila payload rusak; pemanggil yang menangkapnya.
    """
    if not topic.startswith(prefix + "/"):
        return None
    kind = topic[len(prefix) + 1 :]
    now = time.time() if now is None else now

    if kind == "foto":
        if photos is None or retained:
            return None
        store.touch(device_id, now)
        photos.add(payload, now)
        return kind

    handler = HANDLERS.get(kind)
    if handler is None:
        return None
    data = json.loads(payload.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("payload harus berupa objek JSON")
    handler(store, device_id, data, now, retained)
    return kind


@dataclass
class LinkStatus:
    connected: bool = False
    last_error: str = ""
    last_message_at: Optional[float] = None
    messages: int = 0
    rejected: int = 0


class Collector:
    def __init__(self, store: Store, settings: Settings, photos: Optional[PhotoStore] = None):
        self.store = store
        self.settings = settings
        self.photos = photos
        self.status = LinkStatus()
        self._client = None
        self._lock = threading.Lock()

    @property
    def subscriptions(self) -> tuple[str, ...]:
        p = self.settings.topic_prefix
        return (f"{p}/alarm", f"{p}/hasil", f"{p}/foto")

    def start(self) -> None:
        """Non-blocking: koneksi dan reconnect berjalan di thread jaringan paho."""
        import paho.mqtt.client as mqtt  # impor di sini agar logika data bisa diuji tanpa paho

        s = self.settings
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=f"slop-analysis-{uuid.uuid4().hex[:8]}"
        )
        if s.mqtt_username:
            client.username_pw_set(s.mqtt_username, s.mqtt_password)
        if s.mqtt_tls:
            client.tls_set()
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        client.on_connect = self._on_connect
        client.on_connect_fail = self._on_connect_fail
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        self._client = client
        client.connect_async(s.mqtt_host, s.mqtt_port, keepalive=s.mqtt_keepalive)
        client.loop_start()

    def stop(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            client.loop_stop()
            client.disconnect()
        self.status.connected = False

    # ---- callback paho (jalan di thread jaringan) -----------------------------------------------
    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            self.status.connected = False
            self.status.last_error = f"Broker menolak koneksi: {reason_code}"
            logger.error(self.status.last_error)
            return
        self.status.connected = True
        self.status.last_error = ""
        for topic in self.subscriptions:  # subscribe ulang di setiap koneksi
            client.subscribe(topic, qos=0 if topic.endswith("/foto") else 1)
        logger.info("MQTT terhubung ke %s, subscribe %s", self.settings.broker_label, self.subscriptions)

    def _on_connect_fail(self, client, userdata):
        self.status.connected = False
        self.status.last_error = f"Tidak dapat terhubung ke {self.settings.broker_label}"

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties):
        self.status.connected = False
        if reason_code is not None and getattr(reason_code, "is_failure", False):
            self.status.last_error = f"Koneksi terputus: {reason_code}"

    def _on_message(self, client, userdata, msg):
        """Tidak boleh melempar: pesan rusak tidak boleh mematikan thread jaringan."""
        now = time.time()
        try:
            kind = handle_message(
                self.store,
                self.settings.topic_prefix,
                msg.topic,
                msg.payload,
                now,
                device_id=self.settings.device_id,
                retained=bool(msg.retain),
                photos=self.photos,
            )
        except Exception:  # noqa: BLE001
            self.status.rejected += 1
            logger.exception("Gagal memproses %s: %r", msg.topic, msg.payload[:200])
            return
        if kind is not None:
            self.status.messages += 1
            self.status.last_message_at = now
