"""Pemformat angka/waktu: padanan `frontend/src/utils/analytics.js` (locale id-ID, zona WIB)."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

WIB = timezone(timedelta(hours=7), "WIB")  # UTC+7 tetap, tanpa DST; tidak butuh database zona waktu OS
MONTHS_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def _valid(val) -> bool:
    return val is not None and not (isinstance(val, float) and math.isnan(val))


def _id_number(val: float, max_fraction: int) -> str:
    """Intl.NumberFormat('id-ID', {maximumFractionDigits}): titik ribuan, koma desimal, tanpa nol di belakang."""
    q = Decimal(1).scaleb(-max_fraction)
    d = Decimal(str(val)).quantize(q, rounding=ROUND_HALF_UP)
    text = f"{d:,.{max_fraction}f}"
    if max_fraction and "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(",", "\0").replace(".", ",").replace("\0", ".")


def format_number(val, fallback: str = "0") -> str:
    return _id_number(val, 3) if _valid(val) else fallback


def format_percent(val, fallback: str = "0%") -> str:
    return f"{_id_number(val, 1)}%" if _valid(val) else fallback


def _js_round(x: float) -> int:
    return int(math.floor(x + 0.5))


def format_minutes(minutes, fallback: str = "-") -> str:
    if not _valid(minutes):
        return fallback
    if minutes < 1:
        return f"{_js_round(minutes * 60)} dtk"
    if minutes >= 60:
        hours, rem = int(minutes // 60), _js_round(minutes % 60)
        if rem == 60:  # 119,7 menit: jangan tampil "1 jam 60 mnt"
            hours, rem = hours + 1, 0
        return f"{hours} jam {rem} mnt" if rem > 0 else f"{hours} jam"
    return f"{_id_number(minutes, 1)} mnt"


def to_wib(ts: float) -> datetime:
    return datetime.fromtimestamp(ts, WIB)


def today_wib() -> date:
    return datetime.now(WIB).date()


def get_date_preset(days: int) -> tuple[date, date]:
    today = today_wib()
    return today - timedelta(days=days - 1), today


def format_wib_date(d: date) -> str:
    return f"{d.day} {MONTHS_ID[d.month - 1]} {d.year}"


def format_wib_date_short(d: date) -> str:
    return f"{d.day} {MONTHS_ID[d.month - 1]}"


def format_wib_datetime(ts: Optional[float]) -> str:
    if ts is None:
        return "-"
    d = to_wib(ts)
    return f"{d.day} {MONTHS_ID[d.month - 1]} {d.year} {d:%H}.{d:%M} WIB"


def format_location_subtitle(locations: list[dict]) -> str:
    if not locations:
        return "Lokasi: Semua perangkat terpilih"
    shown = [f"{loc.get('lokasi') or 'Perangkat'} ({loc.get('koordinat') or '-'})" for loc in locations[:3]]
    text = f"Lokasi: {'; '.join(shown)}"
    remaining = len(locations) - 3
    return f"{text} (+{remaining} lokasi lain)" if remaining > 0 else text


def time_ago(seconds: float) -> str:
    s = max(0, int(seconds))
    if s < 5:
        return "baru saja"
    if s < 60:
        return f"{s} dtk lalu"
    if s < 3600:
        return f"{s // 60} mnt lalu"
    if s < 86400:
        return f"{s // 3600} jam lalu"
    return f"{s // 86400} hari lalu"


LABELS_ID = {"car": "Mobil", "motorcycle": "Motor", "unknown": "Bukan kendaraan"}


def label_id(label) -> str:
    """Nama label klasifikasi (topik hasil) dalam bahasa Indonesia."""
    return LABELS_ID.get(str(label), str(label) if label else "-")
