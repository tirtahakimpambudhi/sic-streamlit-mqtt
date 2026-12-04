# Dashboard Analisis (Streamlit) — data langsung dari MQTT

Hanya fitur **Analisis** dari frontend (`pages/Analytics.jsx`): filter (7/14/30 hari, rentang tanggal, multi-lokasi),
4 KPI, 3 grafik, tabel ringkasan per lokasi, tabel 50 alert terbaru. Warna, font, panel, tabel, dan sidebar
memakai token yang sama dengan `index.css` (terang & gelap). Tidak butuh backend Django maupun MySQL.

## Menjalankan
```bash
cd mqtt-analysis
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # isi host/user/password broker
cp devices.json.example devices.json                   # nama & koordinat perangkat (opsional)
streamlit run app.py
```
Coba tampilan tanpa perangkat: `python scripts/seed_demo.py --days 21` (data **sintetis**; hapus dengan `--reset`).
Uji publikasi manual: `mosquitto_pub -h localhost -t iot/<ID>/alert -m '{"unitId":0,"eventName":"object_detected","alertType":"warning","distanceCm":12,"location":{"latitude":-7.79,"longitude":110.36}}'`
lalu `-t iot/<ID>/telemetry -m '{"unitId":0,"isObjectDetected":false}'` untuk melepas alarm.

## Cara data dihitung (beda dengan versi database)
| Hal | Di aplikasi web | Di dashboard ini (hanya MQTT) |
|---|---|---|
| Alert | baris `AlertLog` | insiden dari `iot/+/alert`; alert berulang digabung (jeda ≤ 300 dtk, sama dengan backend) |
| **Selesai** | petugas klik *resolve* (REST API) | **alarm dilepas**: perangkat melaporkan `isObjectDetected=false` (telemetry / config/status) |
| Waktu penanganan | `resolved_at − created_at` | `waktu alarm dilepas − created_at` |
| Nama lokasi | tabel `Device` | MQTT tidak membawa nama → `devices.json`, bila kosong "Perangkat <8 karakter id>" |
| Koordinat | `Device.latitude/longitude` | `devices.json`, bila kosong dari `location` pada alert |
| Waktu kejadian | waktu server | waktu pesan diterima (firmware hanya mengirim `millis()`) |

## Batasan yang perlu diketahui
- **Riwayat hanya ada sejak dashboard pertama kali berjalan.** Pesan ESP32 tidak di-retain broker, jadi alert
  yang terjadi saat dashboard mati tidak bisa dipulihkan. Insiden disimpan di SQLite (`data/`) sehingga restart tidak
  menghapus riwayat. Jalankan **satu** instance saja per file database (dua instance akan menghitung ganda).
- Dashboard hanya berlangganan (`telemetry`, `alert`, `config/status`); tidak pernah mengirim perintah ke perangkat.
- Status "selesai" yang diisi petugas di aplikasi web tidak terlihat dari MQTT.

## Struktur
```
app.py                  halaman Streamlit (layout, filter, fragment auto-refresh)
slopmqtt/collector.py   klien paho-mqtt (thread latar) + handler pesan
slopmqtt/store.py       SQLite: insiden, perangkat, aturan gabung/lepas alert
slopmqtt/metrics.py     padanan analytics/services.py (summary, harian, per jam)
slopmqtt/fmt.py         padanan utils/analytics.js (angka id-ID, WIB)
slopmqtt/ui.py          token warna, CSS, komponen HTML   |  slopmqtt/charts.py  grafik Plotly
tests/                  python -m unittest discover -s tests
```
