"""Isi database lokal dengan insiden SINTETIS agar tampilan bisa dicoba tanpa perangkat.

    python scripts/seed_demo.py --days 21          # tambah data demo
    python scripts/seed_demo.py --days 21 --reset  # hapus semua data lalu isi ulang

Data ini palsu. Jangan dipakai untuk analisis nyata; hapus dengan --reset sebelum merekam data asli.
"""
import argparse
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from slopmqtt.config import get_settings  # noqa: E402
from slopmqtt.store import Store  # noqa: E402

DEVICES = [
    ("demo-malioboro", "Jl. Malioboro", -7.79262, 110.36579),
    ("demo-sudirman", "Jl. Jenderal Sudirman", -7.78295, 110.37490),
    ("demo-kaliurang", "Jl. Kaliurang", -7.75950, 110.38120),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=21)
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()

    s = get_settings()
    if args.reset and s.persistent:
        for suffix in ("", "-wal", "-shm"):
            Path(s.db_path + suffix).unlink(missing_ok=True)
    store = Store(s.db_path, merge_window_seconds=s.merge_window_seconds)
    rnd = random.Random(7)
    now = time.time()
    store.set_recording_since(now - args.days * 86400)
    n = 0
    for device_id, name, lat, lon in DEVICES:
        store.register_device(device_id, name=name, latitude=lat, longitude=lon, now=now - args.days * 86400)
        for day in range(args.days):
            base = now - day * 86400
            for _ in range(rnd.randint(0, 6)):
                hour = int(min(23, max(0, rnd.choice([rnd.gauss(12, 2), rnd.gauss(17, 2)]))))  # jam ramai WIB
                t = base - (base % 86400) + (hour - 7) * 3600 + rnd.randint(0, 3599)
                if t > now:
                    continue
                minutes = rnd.lognormvariate(math.log(15), 0.7)
                repeats = max(1, int(minutes))
                released = t + minutes * 60 if rnd.random() < 0.85 and t + minutes * 60 < now else None
                store.insert_incident(device_id, rnd.choice([0, 0, 1]), t, last_occurred_at=t + (repeats - 1) * 60,
                                      released_at=released, occurrences=repeats, distance_cm=round(rnd.uniform(5, 40), 1))
                n += 1
    print(f"{n} insiden demo ditulis ke {s.db_path}")


if __name__ == "__main__":
    main()
