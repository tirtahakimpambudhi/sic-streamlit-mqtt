"""Grafik Plotly yang meniru tiga grafik Recharts di pages/Analytics.jsx.

Plotly tidak bisa memakai CSS variable, jadi warna diambil dari token yang sama (ui.TOKENS) sesuai tema aktif.
"""
from __future__ import annotations

import math
from datetime import date

from . import fmt
from .ui import rgb

# Palet lokasi: salinan COLORS di Analytics.jsx
COLORS = ["#2563eb", "#16a34a", "#ea580c", "#9333ea", "#0891b2", "#d97706", "#dc2626"]
FONT = "Inter, system-ui, 'Segoe UI', sans-serif"
HEIGHT = 280  # ResponsiveContainer height={280}
GRID = "rgba(204, 204, 204, 0.15)"  # CartesianGrid strokeDasharray="3 3" opacity={0.15}


def _go():
    import plotly.graph_objects as go

    return go


def _layout(theme: str, legend: bool = True) -> dict:
    muted, surface, line, ink = (rgb(theme, n) for n in ("muted", "surface", "line", "ink"))
    return dict(
        height=HEIGHT,
        margin=dict(l=8, r=8, t=8, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=12, color=muted),
        hoverlabel=dict(bgcolor=surface, bordercolor=line, font=dict(family=FONT, size=12, color=ink)),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="top", y=-0.2, xanchor="center", x=0.5, font=dict(size=12)),
        dragmode=False,
    )


def _axis(theme: str, **extra) -> dict:
    muted = rgb(theme, "muted")
    return dict(
        showgrid=True, gridcolor=GRID, griddash="dash", zeroline=False,
        showline=True, linecolor=muted, ticks="outside", tickcolor=muted,
        automargin=True, fixedrange=True, **extra,
    )


def _count_axis(theme: str, max_value: int, **extra) -> dict:
    """Sumbu jumlah bulat (allowDecimals={false})."""
    opts = dict(tickformat="d", rangemode="tozero", **extra)
    if max_value <= 8:
        opts["dtick"] = 1
    return _axis(theme, **opts)


def _thin(labels: list[str], target: int = 14) -> tuple[list[int], list[str]]:
    step = max(1, math.ceil(len(labels) / target))
    idx = list(range(0, len(labels), step))
    return idx, [labels[i] for i in idx]


def _stack_figure(theme: str, xs: list[str], tick_idx: list[int], tick_text: list[str], series: list[tuple]):
    """series: (nama, koordinat, nilai-per-x) per lokasi."""
    go = _go()
    fig = go.Figure()
    for i, (name, coord, ys) in enumerate(series):
        label = f"{name} [{coord}]" if coord and coord != "-" else name
        fig.add_bar(
            x=xs, y=ys, name=name, marker_color=COLORS[i % len(COLORS)],
            hovertemplate=f"{label}: %{{y}} alert<extra></extra>",
        )
    top = max((sum(col) for col in zip(*[s[2] for s in series])), default=0)
    fig.update_layout(barmode="stack", hovermode="x unified", **_layout(theme))
    fig.update_xaxes(
        type="category", categoryorder="array", categoryarray=xs, tickmode="array",
        tickvals=[xs[i] for i in tick_idx], ticktext=tick_text, **_axis(theme),
    )
    fig.update_yaxes(**_count_axis(theme, top))
    return fig


def daily_figure(rows: list[dict], locations: list[dict], theme: str):
    """Bar bertumpuk jumlah alert per hari per lokasi."""
    coords = {loc["lokasi"]: loc["koordinat"] for loc in locations}
    dates = sorted({r["tanggal"] for r in rows})
    names = list(dict.fromkeys(r["lokasi"] for r in rows))
    value = {(r["lokasi"], r["tanggal"]): r["alert"] for r in rows}
    parsed = [date.fromisoformat(d) for d in dates]
    xs = [f"Tanggal: {fmt.format_wib_date(d)}" for d in parsed]  # judul tooltip, seperti labelFormatter
    tick_idx, tick_text = _thin([fmt.format_wib_date_short(d) for d in parsed])
    series = [(n, coords.get(n, ""), [value.get((n, d), 0) for d in dates]) for n in names]
    return _stack_figure(theme, xs, tick_idx, tick_text, series)


def hourly_figure(rows: list[dict], locations: list[dict], theme: str):
    """Bar bertumpuk distribusi alert per jam 00:00-23:00 WIB."""
    coords = {loc["lokasi"]: loc["koordinat"] for loc in locations}
    names = list(dict.fromkeys(r["lokasi"] for r in rows))
    value = {(r["lokasi"], r["jam"]): r["alert"] for r in rows}
    xs = [f"Pukul: {h:02d}:00 WIB" for h in range(24)]
    tick_text = [f"{h:02d}:00" for h in range(24)]
    series = [(n, coords.get(n, ""), [value.get((n, h), 0) for h in range(24)]) for n in names]
    return _stack_figure(theme, xs, list(range(24)), tick_text, series)


def location_figure(locations: list[dict], theme: str):
    """Bar horizontal jumlah alert per lokasi (warna aksen)."""
    go = _go()
    fig = go.Figure(
        go.Bar(
            x=[loc["alert"] for loc in locations],
            y=[loc["lokasi"] for loc in locations],
            orientation="h",
            marker_color=rgb(theme, "accent"),
            customdata=[[loc["koordinat"], loc["terbuka"]] for loc in locations],
            hovertemplate="%{y} [%{customdata[0]}]: %{x} alert (%{customdata[1]} terbuka)<extra></extra>",
        )
    )
    fig.update_layout(**_layout(theme, legend=False))
    try:  # sudut membulat butuh Plotly >= 5.19; di versi lama dilewati
        fig.update_layout(barcornerradius=4)
    except ValueError:
        pass
    fig.update_xaxes(**_count_axis(theme, max((loc["alert"] for loc in locations), default=0)))
    fig.update_yaxes(type="category", autorange="reversed", **_axis(theme))
    return fig


LABEL_COLORS = {"car": "#2563eb", "motorcycle": "#ea580c"}


def detection_hourly_figure(rows: list[dict], theme: str):
    """Bar bertumpuk sampel kendaraan (hasil klasifikasi) per jam 00:00-23:00 WIB, per label."""
    go = _go()
    labels = list(dict.fromkeys(r["label"] for r in rows))
    value = {(r["label"], r["jam"]): r["sampel"] for r in rows}
    xs = [f"Pukul: {h:02d}:00 WIB" for h in range(24)]
    fig = go.Figure()
    for i, lab in enumerate(labels):
        name = fmt.label_id(lab)
        fig.add_bar(
            x=xs, y=[value.get((lab, h), 0) for h in range(24)], name=name,
            marker_color=LABEL_COLORS.get(lab, COLORS[(i + 2) % len(COLORS)]),
            hovertemplate=f"{name}: %{{y}} sampel<extra></extra>",
        )
    top = max((sum(value.get((lab, h), 0) for lab in labels) for h in range(24)), default=0)
    fig.update_layout(barmode="stack", hovermode="x unified", **_layout(theme))
    fig.update_xaxes(
        type="category", categoryorder="array", categoryarray=xs, tickmode="array",
        tickvals=xs, ticktext=[f"{h:02d}:00" for h in range(24)], **_axis(theme),
    )
    fig.update_yaxes(**_count_axis(theme, top))
    return fig
