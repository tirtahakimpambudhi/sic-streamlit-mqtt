"""Dashboard Analisis Pelanggaran (Streamlit) dengan data langsung dari MQTT.

Hanya fitur Analisis dari frontend (pages/Analytics.jsx): filter, 4 KPI, 3 grafik, tabel ringkasan per
lokasi, dan tabel alert terbaru. Jalankan:  streamlit run app.py
"""
from __future__ import annotations

import inspect
import time
from datetime import datetime
from pathlib import Path

import streamlit as st

from slopmqtt import charts, fmt, metrics, ui
from slopmqtt.config import ROOT, get_settings
from slopmqtt.runtime import build_runtime

settings = get_settings()


def _page_icon():
    try:
        from PIL import Image

        return Image.open(Path(ROOT) / "assets" / "favicon.png")
    except Exception:  # noqa: BLE001
        return "🅿️"


st.set_page_config(page_title=ui.PAGE_TITLE, page_icon=_page_icon(), layout="wide", initial_sidebar_state="expanded")


@st.cache_resource(show_spinner=False)
def get_runtime():
    """Satu koneksi MQTT + satu Store per proses, dibagi semua sesi browser."""
    return build_runtime(settings)


rt = get_runtime()


def live(fn):
    """Fragment yang menyegarkan dirinya sendiri (REFRESH_SECONDS), tanpa mengulang seluruh halaman."""
    return st.fragment(run_every=settings.refresh_seconds or None)(fn)


# ---- tema (ThemeContext.jsx): tersimpan di query param ?theme=, awalnya mengikuti tema sistem --------------
def init_theme() -> str:
    if "theme" not in st.session_state:
        theme = st.query_params.get("theme")
        if theme not in ("light", "dark"):
            try:
                theme = st.context.theme.type
            except Exception:  # noqa: BLE001
                theme = "light"
        st.session_state["theme"] = theme if theme in ("light", "dark") else "light"
    return st.session_state["theme"]


def toggle_theme() -> None:
    st.session_state["theme"] = "light" if st.session_state["theme"] == "dark" else "dark"
    st.query_params["theme"] = st.session_state["theme"]


def plot(fig, key: str) -> None:
    kwargs = {"theme": None, "config": {"displayModeBar": False}, "key": key}
    if "width" in inspect.signature(st.plotly_chart).parameters:  # Streamlit baru
        st.plotly_chart(fig, width="stretch", **kwargs)
    else:
        st.plotly_chart(fig, use_container_width=True, **kwargs)


theme = init_theme()
st.markdown(ui.build_css(theme), unsafe_allow_html=True)


# ---- sidebar (Navbar.jsx) ------------------------------------------------------------------------------
@live
def sidebar_status() -> None:
    link, devices = rt.collector.status, rt.store.devices()
    ago = fmt.time_ago(time.time() - link.last_message_at) if link.last_message_at else "belum ada"
    st.markdown(
        ui.account_html(
            link.connected, settings.broker_label, sum(d.is_online for d in devices), len(devices), ago, link.last_error
        ),
        unsafe_allow_html=True,
    )


with st.sidebar:
    st.markdown(ui.sidebar_top_html(), unsafe_allow_html=True)
    with st.container(key="account"):
        dark = theme == "dark"
        st.button(
            "Mode terang" if dark else "Mode gelap",
            key="theme_toggle",
            icon=":material/light_mode:" if dark else ":material/dark_mode:",
            on_click=toggle_theme,
        )
        sidebar_status()

# ---- header halaman ------------------------------------------------------------------------------------
st.markdown(ui.page_header_html(), unsafe_allow_html=True)


# ---- FilterBar (components/analytics/FilterBar.jsx) ------------------------------------------------------
def set_preset(days: int) -> None:
    st.session_state["date_range"] = fmt.get_date_preset(days)


def clear_devices(ids: list[str]) -> None:
    for device_id in ids:
        st.session_state[f"dev_{device_id}"] = False


def filter_bar() -> metrics.Filters | None:
    devices = rt.store.devices()
    ids = [d.device_id for d in devices]
    selected = tuple(i for i in ids if st.session_state.get(f"dev_{i}"))
    st.session_state.setdefault("date_range", fmt.get_date_preset(14))

    with st.container(key="filterbar"):
        c_presets, c_date, c_dev, c_right = st.columns([2.1, 2.7, 2.2, 3.4], vertical_alignment="center")
        with c_presets:
            with st.container(key="presets"):
                for col, days in zip(st.columns(3), (7, 14, 30)):
                    col.button(f"{days} Hari", key=f"preset_{days}", on_click=set_preset, args=(days,))
        with c_date:
            st.date_input(
                "Rentang tanggal", key="date_range", format="YYYY-MM-DD", label_visibility="collapsed"
            )
        with c_dev:
            label = "Semua Titik Lokasi" if not selected else f"{len(selected)} Lokasi Dipilih"
            with st.popover(label):
                st.button(
                    "Semua Titik Lokasi" + ("  ✓" if not selected else ""),
                    key="dev_all", on_click=clear_devices, args=(ids,),
                )
                st.divider()
                if not devices:
                    st.caption("Belum ada perangkat terdeteksi.")
                for d in devices:
                    text = f"**{d.name}**" + (f" · `{d.latitude:.4f}, {d.longitude:.4f}`" if d.koordinat != "-" else "")
                    st.checkbox(text, key=f"dev_{d.device_id}")
        with c_right:
            c_tz, c_btn = st.columns([1.5, 1], vertical_alignment="center")
            c_tz.markdown(ui.tz_note_html(), unsafe_allow_html=True)
            c_btn.button("Segarkan data", key="refresh", icon=":material/refresh:")

    value = st.session_state.get("date_range")
    picked = list(value) if isinstance(value, (tuple, list)) else [value]
    if not picked or picked[0] is None:
        return None
    # Saat pengguna baru memilih tanggal awal, rentang sementara = satu hari.
    filters = metrics.Filters(picked[0], picked[-1], selected)
    try:
        return filters.validate()
    except metrics.FilterError as exc:
        st.markdown(ui.error_html(str(exc)), unsafe_allow_html=True)
        return None


# ---- isi analisis (pages/Analytics.jsx) -------------------------------------------------------------------
def chart_card(key: str, title: str, locations: list[dict], empty: bool, build_figure) -> None:
    with st.container(key=f"chart_{key}"):
        st.markdown(ui.chart_header_html(title, fmt.format_location_subtitle(locations)), unsafe_allow_html=True)
        if empty:
            st.markdown(ui.chart_empty_html(), unsafe_allow_html=True)
        else:
            plot(build_figure(), key=f"plot_{key}")


def banners(filters: metrics.Filters, analysis: metrics.Analysis) -> None:
    link = rt.collector.status
    if not link.connected and link.last_error:
        st.markdown(
            ui.error_html(f"Tidak dapat terhubung ke broker MQTT ({settings.broker_label}). {link.last_error}"),
            unsafe_allow_html=True,
        )
    topics = ", ".join(f"<code>{ui.esc(t)}</code>" for t in rt.collector.subscriptions)
    if not analysis.devices and rt.store.incident_count() == 0:
        st.markdown(
            ui.notice_html(
                "Menunggu data dari perangkat.",
                f"Dashboard berlangganan {topics} di broker <code>{ui.esc(settings.broker_label)}</code>. "
                "Perangkat dan riwayat alert muncul otomatis begitu pesan pertama diterima.",
            ),
            unsafe_allow_html=True,
        )
        return
    since = datetime.fromtimestamp(rt.store.recording_since(), fmt.WIB).date()
    if filters.start < since or not settings.persistent:
        extra = (
            ""
            if settings.persistent
            else " Penyimpanan dimatikan (<code>DATA_DB_PATH=:memory:</code>), riwayat hilang saat dashboard dimatikan."
        )
        st.markdown(
            ui.notice_html(
                f"Riwayat tercatat sejak {fmt.format_wib_date(since)}.",
                "Broker MQTT tidak menyimpan pesan lama, jadi dashboard hanya merekam alert yang masuk selama "
                f"berjalan; periode sebelum tanggal itu tampil kosong.{extra}",
            ),
            unsafe_allow_html=True,
        )


def photo_section(limit: int = 6) -> None:
    """Foto kendaraan terbaru dari topik <prefix>/foto."""
    photos = rt.photos.latest(limit)
    with st.container(key="photos"):
        st.markdown("#### Foto Kendaraan Terdeteksi")
        if not photos:
            st.caption(f"Belum ada foto. Dashboard menunggu JPEG di topik {settings.topic_prefix}/foto.")
            return
        for row in range(0, len(photos), 3):
            for col, (ts, data) in zip(st.columns(3), photos[row : row + 3]):
                col.image(data, caption=fmt.format_wib_datetime(ts))


def alarm_section() -> None:
    """Saat alarm true: tampilkan apa yang dideteksi (label, keyakinan, durasi) + foto terbaru."""
    res = rt.store.latest_result(settings.device_id)
    now = time.time()
    if not res or not res["alarm"] or now - res["ts"] > max(settings.online_window_seconds, 10):
        return
    st.markdown(ui.alarm_banner_html(res, fmt.time_ago(now - res["ts"])), unsafe_allow_html=True)
    latest = rt.photos.latest(1)
    if latest:
        ts, data = latest[0]
        st.image(data, caption=f"Foto terakhir · {fmt.format_wib_datetime(ts)}", width=360)


def detection_section(analysis: metrics.Analysis, locations: list[dict]) -> None:
    """Satu analisis untuk topik <prefix>/hasil: KPI klasifikasi, kendaraan per jam, tabel per label."""
    det = analysis.detection
    st.markdown(ui.detection_kpi_grid_html(det), unsafe_allow_html=True)
    chart_card(
        "detect", "Kendaraan Terdeteksi per Jam (00:00 - 23:00 WIB)", locations, not det["jam_kendaraan"],
        lambda: charts.detection_hourly_figure(det["jam_kendaraan"], theme),
    )
    st.markdown(ui.detection_table_html(det["per_label"]), unsafe_allow_html=True)


@live
def analysis_view(filters: metrics.Filters) -> None:
    analysis = metrics.analyze(rt.store, filters)
    summary = analysis.summary
    locations = summary["per_lokasi"]

    banners(filters, analysis)
    alarm_section()
    st.markdown(ui.kpi_grid_html(summary), unsafe_allow_html=True)

    left, right = st.columns(2)
    with left:
        chart_card(
            "daily", "Jumlah Alert per Hari", locations, not analysis.daily,
            lambda: charts.daily_figure(analysis.daily, locations, theme),
        )
    with right:
        chart_card(
            "location", "Jumlah Alert per Lokasi", locations, not locations,
            lambda: charts.location_figure(locations, theme),
        )
    chart_card(
        "hourly", "Distribusi Alert per Jam (00:00 - 23:00 WIB)", locations, not analysis.hourly,
        lambda: charts.hourly_figure(analysis.hourly, locations, theme),
    )

    st.markdown(ui.summary_table_html(locations), unsafe_allow_html=True)
    detection_section(analysis, locations)
    names = {d.device_id: d.name for d in analysis.devices}
    st.markdown(ui.recent_alerts_html(analysis.recent, names), unsafe_allow_html=True)
    photo_section()


active = filter_bar()
if active is not None:
    analysis_view(active)
