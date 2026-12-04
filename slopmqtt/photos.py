"""Penyimpanan foto kendaraan dari topik MQTT `<prefix>/foto` (payload = JPEG biner).

Foto dikirim ESP32-CAM tiap ~5 dtk selama kendaraan terdeteksi, jadi penyimpanan dibatasi: satu foto disimpan
per PHOTO_MIN_INTERVAL_SECONDS dan hanya PHOTO_KEEP foto terbaru yang dipertahankan di disk.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from pathlib import Path
from typing import Optional

JPEG_SOI = b"\xff\xd8"
MAX_BYTES = 2_000_000


class PhotoStore:
    def __init__(self, directory: str = "", keep: int = 100, min_interval: int = 10):
        self._dir = Path(directory) if directory else None
        self._keep = max(1, keep)
        self._min_interval = max(0, min_interval)
        self._lock = threading.Lock()
        self._last_saved = 0.0
        self._mem: deque = deque(maxlen=20)  # dipakai bila PHOTO_DIR kosong (hanya di memori)
        self.received = 0
        if self._dir is not None:
            self._dir.mkdir(parents=True, exist_ok=True)

    def add(self, data: bytes, now: Optional[float] = None) -> bool:
        """Simpan foto. True bila disimpan, False bila dilewati karena jeda minimal. ValueError bila bukan JPEG."""
        now = time.time() if now is None else now
        if not data.startswith(JPEG_SOI) or len(data) > MAX_BYTES:
            raise ValueError("payload foto bukan JPEG yang valid")
        with self._lock:
            self.received += 1
            if now - self._last_saved < self._min_interval:
                return False
            self._last_saved = now
            if self._dir is None:
                self._mem.appendleft((now, data))
                return True
            stamp = int(now * 1000)
            tmp, final = self._dir / f".{stamp}.tmp", self._dir / f"{stamp}.jpg"
            tmp.write_bytes(data)
            tmp.replace(final)
            for old in sorted(self._dir.glob("*.jpg"))[: -self._keep]:
                old.unlink(missing_ok=True)
            return True

    def latest(self, limit: int = 6) -> list[tuple[float, bytes]]:
        """Foto terbaru dulu: [(epoch_detik, bytes_jpeg), ...]."""
        with self._lock:
            if self._dir is None:
                return list(self._mem)[:limit]
            files = sorted(self._dir.glob("*.jpg"), reverse=True)[:limit]
        out = []
        for f in files:
            try:
                out.append((int(f.stem) / 1000.0, f.read_bytes()))
            except (OSError, ValueError):
                continue
        return out
