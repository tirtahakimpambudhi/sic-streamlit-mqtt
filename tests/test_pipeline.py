"""Jalankan: python -m unittest discover -s tests -v  (hanya stdlib; tidak butuh broker, paho, atau Streamlit)."""
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from slopmqtt import fmt  # noqa: E402
from slopmqtt.collector import handle_message  # noqa: E402
from slopmqtt.metrics import FilterError, Filters, analyze  # noqa: E402
from slopmqtt.store import Store  # noqa: E402

DEV = "dev-aaaa-1111"
T0 = datetime(2026, 11, 20, 3, 0, tzinfo=timezone.utc).timestamp()  # 10:00 WIB


def alert(unit=0, lat=-7.79, lon=110.36, dist=12.5):
    return json.dumps({
        "unitId": unit, "eventName": "object_detected", "alertType": "warning",
        "alertMessage": "An object has been detected and confirmed.", "distanceCm": dist,
        "isObjectDetected": True, "location": {"latitude": lat, "longitude": lon},
    }).encode()


def telemetry(unit=0, detected=True):
    return json.dumps({"unitId": unit, "isObjectDetected": detected, "detectionState": "confirmed"}).encode()


def send(store, kind, payload, now, device=DEV):
    return handle_message(store, "iot", f"iot/{device}/{kind}", payload, now)


class IngestTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:", merge_window_seconds=300)

    def test_repeated_alerts_merge_into_one_open_incident(self):
        send(self.store, "alert", alert(), T0)
        send(self.store, "alert", alert(), T0 + 60)
        send(self.store, "alert", alert(), T0 + 120)
        (inc,) = self.store.incidents_between(T0 - 1, T0 + 999)
        self.assertEqual(inc.occurrences, 3)
        self.assertFalse(inc.is_resolved)

    def test_gap_longer_than_merge_window_opens_new_incident(self):
        send(self.store, "alert", alert(), T0)
        send(self.store, "alert", alert(), T0 + 301)
        self.assertEqual(len(self.store.incidents_between(T0 - 1, T0 + 999)), 2)

    def test_other_unit_is_separate_incident(self):
        send(self.store, "alert", alert(unit=0), T0)
        send(self.store, "alert", alert(unit=1), T0 + 1)
        self.assertEqual(len(self.store.incidents_between(T0 - 1, T0 + 999)), 2)

    def test_release_via_telemetry_resolves_and_new_alert_is_new_incident(self):
        send(self.store, "alert", alert(), T0)
        send(self.store, "telemetry", telemetry(detected=True), T0 + 5)  # masih menyala: tidak selesai
        self.assertFalse(self.store.incidents_between(T0 - 1, T0 + 999)[0].is_resolved)
        send(self.store, "telemetry", telemetry(detected=False), T0 + 600)  # 10 menit kemudian dilepas
        inc = self.store.incidents_between(T0 - 1, T0 + 999)[0]
        self.assertTrue(inc.is_resolved)
        self.assertAlmostEqual(inc.handling_minutes, 10.0)
        send(self.store, "alert", alert(), T0 + 650)
        self.assertEqual(len(self.store.incidents_between(T0 - 1, T0 + 999)), 2)

    def test_release_via_config_status(self):
        send(self.store, "alert", alert(unit=1), T0)
        status = json.dumps({"units": [{"unitId": 0, "isObjectDetected": False},
                                       {"unitId": 1, "isObjectDetected": False}]}).encode()
        send(self.store, "config/status", status, T0 + 120)
        self.assertTrue(self.store.incidents_between(T0 - 1, T0 + 999)[0].is_resolved)

    def test_telemetry_without_flag_does_not_release(self):
        send(self.store, "alert", alert(), T0)
        send(self.store, "telemetry", json.dumps({"unitId": 0}).encode(), T0 + 5)
        self.assertFalse(self.store.incidents_between(T0 - 1, T0 + 999)[0].is_resolved)

    def test_bad_payloads_raise_and_unknown_topics_are_ignored(self):
        with self.assertRaises(ValueError):
            send(self.store, "alert", b"not json", T0)
        with self.assertRaises(ValueError):
            send(self.store, "alert", b"[1,2]", T0)
        with self.assertRaises(ValueError):
            send(self.store, "alert", json.dumps({"eventName": "x"}).encode(), T0)  # tanpa unitId
        self.assertIsNone(handle_message(self.store, "iot", "iot/x/release", b"{}", T0))
        self.assertIsNone(handle_message(self.store, "iot", "other/x/alert", alert(), T0))
        self.assertEqual(self.store.incident_count(), 0)

    def test_device_online_window_and_location(self):
        send(self.store, "telemetry", telemetry(), T0)
        send(self.store, "alert", alert(lat=-7.80123, lon=110.4), T0 + 1)
        (d,) = self.store.devices(now=T0 + 10)
        self.assertTrue(d.is_online)
        self.assertEqual(d.koordinat, "-7.80123, 110.40000")
        self.assertFalse(self.store.devices(now=T0 + 60)[0].is_online)
        self.assertEqual(d.name, "Perangkat dev-aaaa")

    def test_devices_json_overrides_name_and_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "devices.json"
            path.write_text(json.dumps({DEV: {"name": "Jl. Malioboro", "latitude": -7.7926, "longitude": 110.3658},
                                        "belum-terlihat": {"name": "Cadangan"}}), encoding="utf-8")
            store = Store(":memory:", devices_file=str(path))
            send(store, "alert", alert(lat=0.0, lon=0.0), T0)
            names = {d.device_id: d for d in store.devices()}
            self.assertEqual(names[DEV].name, "Jl. Malioboro")
            self.assertEqual(names[DEV].koordinat, "-7.79260, 110.36580")
            self.assertIn("belum-terlihat", names)  # terdaftar di file walau belum mengirim data

    def test_persistence_survives_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "x.sqlite3")
            s1 = Store(db)
            send(s1, "alert", alert(), T0)
            s1.close()
            s2 = Store(db)
            self.assertEqual(s2.incident_count(), 1)
            send(s2, "telemetry", telemetry(detected=False), T0 + 30)  # dilepas saat dashboard baru menyala
            self.assertTrue(s2.incidents_between(T0 - 1, T0 + 999)[0].is_resolved)


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.store.register_device("a", name="Alpha", latitude=-7.8, longitude=110.3)
        self.store.register_device("b", name="Beta", latitude=-7.7, longitude=110.4)
        # WIB = UTC+7. 17:30 UTC 19 Nov = 00:30 WIB 20 Nov (hari & jam harus pindah).
        ins = self.store.insert_incident
        ins("a", 0, datetime(2026, 11, 19, 17, 30, tzinfo=timezone.utc).timestamp(),
            released_at=datetime(2026, 11, 19, 17, 40, tzinfo=timezone.utc).timestamp())  # 10 menit
        ins("a", 0, datetime(2026, 11, 20, 3, 0, tzinfo=timezone.utc).timestamp(),
            released_at=datetime(2026, 11, 20, 3, 30, tzinfo=timezone.utc).timestamp())  # 30 menit
        ins("a", 1, datetime(2026, 11, 20, 3, 10, tzinfo=timezone.utc).timestamp())  # terbuka, 10:10 WIB
        ins("b", 0, datetime(2026, 11, 21, 10, 0, tzinfo=timezone.utc).timestamp(),
            released_at=datetime(2026, 11, 21, 10, 20, tzinfo=timezone.utc).timestamp())  # 20 menit
        self.f = Filters(date(2026, 11, 20), date(2026, 11, 21))

    def test_summary_matches_backend_rules(self):
        s = analyze(self.store, self.f).summary
        self.assertEqual((s["total_alert"], s["alert_terbuka"]), (4, 1))
        self.assertEqual(s["persen_selesai"], 75.0)
        self.assertEqual(s["median_waktu_penanganan_menit"], 20.0)  # median(10, 30, 20)
        alpha = next(p for p in s["per_lokasi"] if p["lokasi"] == "Alpha")
        self.assertEqual((alpha["alert"], alpha["terbuka"]), (3, 1))
        self.assertEqual(alpha["median_penanganan_menit"], 20.0)
        self.assertEqual(alpha["koordinat"], "-7.80000, 110.30000")

    def test_peak_hour_uses_wib_not_utc(self):
        alpha = next(p for p in analyze(self.store, self.f).summary["per_lokasi"] if p["lokasi"] == "Alpha")
        self.assertEqual(alpha["jam_puncak"], 10)

    def test_daily_grid_is_zero_filled_and_wib_dated(self):
        rows = analyze(self.store, self.f).daily
        self.assertEqual(len(rows), 2 * 2)  # 2 hari x 2 perangkat
        got = {(r["tanggal"], r["lokasi"]): r["alert"] for r in rows}
        self.assertEqual(got[("2026-11-20", "Alpha")], 3)  # termasuk yang 17:30 UTC (00:30 WIB 20 Nov)
        self.assertEqual(got[("2026-11-21", "Alpha")], 0)
        self.assertEqual(got[("2026-11-21", "Beta")], 1)

    def test_hourly_grid_has_24_hours_per_device(self):
        rows = analyze(self.store, self.f).hourly
        self.assertEqual(len(rows), 24 * 2)
        self.assertEqual(sum(r["alert"] for r in rows), 4)

    def test_device_filter_and_empty_range(self):
        s = analyze(self.store, Filters(self.f.start, self.f.end, ("b",))).summary
        self.assertEqual((s["total_alert"], len(s["per_lokasi"])), (1, 1))
        empty = analyze(self.store, Filters(date(2026, 1, 1), date(2026, 1, 2))).summary
        self.assertEqual((empty["total_alert"], empty["persen_selesai"], empty["median_waktu_penanganan_menit"]),
                         (0, 0.0, None))

    def test_recent_alerts_ignore_date_range_and_cap_at_50(self):
        for k in range(60):
            self.store.insert_incident("b", 0, 1_700_000_000 + k)
        self.assertEqual(len(analyze(self.store, self.f).recent), 50)
        recent = analyze(self.store, Filters(date(2026, 1, 1), date(2026, 1, 2), ("a",))).recent
        self.assertEqual({i.device_id for i in recent}, {"a"})  # rentang tanggal tidak membatasi, perangkat ya

    def test_validation_messages(self):
        with self.assertRaisesRegex(FilterError, "Tanggal mulai"):
            analyze(self.store, Filters(date(2026, 11, 21), date(2026, 11, 20)))
        with self.assertRaisesRegex(FilterError, "maksimal 90 hari"):
            analyze(self.store, Filters(date(2026, 1, 1), date(2026, 6, 1)))
        analyze(self.store, Filters(date(2026, 1, 1), date(2026, 4, 1)))  # tepat 90 hari: boleh


class FormatTests(unittest.TestCase):
    def test_numbers_idid(self):
        self.assertEqual(fmt.format_number(1234567), "1.234.567")
        self.assertEqual(fmt.format_number(None), "0")
        self.assertEqual(fmt.format_percent(85.7), "85,7%")
        self.assertEqual(fmt.format_percent(100.0), "100%")
        self.assertEqual(fmt.format_percent(None), "0%")

    def test_minutes_like_frontend(self):
        self.assertEqual(fmt.format_minutes(0.5), "30 dtk")
        self.assertEqual(fmt.format_minutes(12.5), "12,5 mnt")
        self.assertEqual(fmt.format_minutes(20.0), "20 mnt")
        self.assertEqual(fmt.format_minutes(90), "1 jam 30 mnt")
        self.assertEqual(fmt.format_minutes(120), "2 jam")
        self.assertEqual(fmt.format_minutes(119.7), "2 jam")
        self.assertEqual(fmt.format_minutes(None), "-")

    def test_wib_dates(self):
        ts = datetime(2026, 11, 19, 17, 30, tzinfo=timezone.utc).timestamp()
        self.assertEqual(fmt.format_wib_datetime(ts), "20 Nov 2026 00.30 WIB")
        self.assertEqual(fmt.format_wib_date(date(2026, 8, 5)), "5 Agu 2026")
        self.assertEqual(fmt.format_wib_date_short(date(2026, 5, 1)), "1 Mei")

    def test_location_subtitle(self):
        locs = [{"lokasi": n, "koordinat": "1, 2"} for n in "ABCDE"]
        self.assertEqual(fmt.format_location_subtitle([]), "Lokasi: Semua perangkat terpilih")
        self.assertEqual(fmt.format_location_subtitle(locs),
                         "Lokasi: A (1, 2); B (1, 2); C (1, 2) (+2 lokasi lain)")


if __name__ == "__main__":
    unittest.main()
