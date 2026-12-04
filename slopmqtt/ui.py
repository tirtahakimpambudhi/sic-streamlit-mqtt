"""Tampilan: token warna + CSS + potongan HTML yang meniru frontend React (src/index.css, tailwind.config.js,
components/*.jsx, pages/Analytics.jsx).

Aturan HTML untuk st.markdown(unsafe_allow_html=True): tanpa baris kosong dan tanpa indentasi di awal baris,
jika tidak Markdown mengubahnya menjadi blok kode. Semua builder di sini mengembalikan satu baris string.
"""
from __future__ import annotations

import html
import re
from typing import Optional

from . import fmt

APP_NAME_FULL = (
    "Sistem Monitoring dan Peringatan Dini Pelanggaran Bahu Jalan (Parkir Liar) "
    "Berbasis IoT dan Dashboard Web Interaktif"
)
APP_NAME_SHORT = "Peringatan Dini Bahu Jalan"
PAGE_TITLE = "Monitoring & Peringatan Dini Pelanggaran Bahu Jalan (Parkir Liar)"

# Token warna: salinan persis dari :root dan .dark di frontend/src/index.css (triplet RGB).
TOKENS = {
    "light": {
        "canvas": "244 246 244", "surface": "255 255 255", "sunken": "236 240 237", "ink": "20 33 24",
        "muted": "82 98 88", "line": "222 228 223",
        "accent": "76 175 80", "accent-strong": "67 160 71", "accent-ink": "12 38 18",
        "accent-soft": "229 244 230", "accent-text": "30 110 36",
        "tech": "0 128 128", "tech-soft": "223 242 241", "tech-text": "0 100 100",
        "warn": "255 191 0", "warn-soft": "255 245 214", "warn-text": "128 80 0",
        "danger": "197 48 48", "danger-soft": "253 232 230", "on-danger": "255 255 255",
        "ok": "46 125 50", "ok-soft": "229 244 230",
    },
    "dark": {
        "canvas": "13 20 16", "surface": "21 30 24", "sunken": "28 39 32", "ink": "232 240 234",
        "muted": "160 177 166", "line": "43 57 48",
        "accent": "76 175 80", "accent-strong": "94 190 98", "accent-ink": "8 30 12",
        "accent-soft": "26 52 31", "accent-text": "129 199 132",
        "tech": "0 150 150", "tech-soft": "16 50 50", "tech-text": "82 208 206",
        "warn": "255 191 0", "warn-soft": "58 47 10", "warn-text": "255 205 60",
        "danger": "240 110 106", "danger-soft": "66 28 28", "on-danger": "34 8 8",
        "ok": "102 187 106", "ok-soft": "26 52 31",
    },
}


def rgb(theme: str, name: str, alpha: Optional[float] = None) -> str:
    r, g, b = TOKENS[theme][name].split()
    return f"rgba({r}, {g}, {b}, {alpha})" if alpha is not None else f"rgb({r}, {g}, {b})"


def esc(value) -> str:
    # "$" di-escape agar tidak dibaca sebagai rumus KaTeX oleh renderer markdown Streamlit.
    return html.escape(str(value), quote=True).replace("$", "&#36;")


# --------------------------------------------------------------------------------------------------
# Ikon: path lucide-react (viewBox 24, stroke 2) seperti yang dipakai komponen frontend.
# --------------------------------------------------------------------------------------------------
ICONS = {
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    "alert-circle": '<circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/>'
                    '<line x1="12" x2="12.01" y1="16" y2="16"/>',
    "check-circle": '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "bar-chart": '<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
    "alert-triangle": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/>'
                      '<path d="M12 9v4"/><path d="M12 17h.01"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
}
ICONS["car"] = (
    '<path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5'
    'c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2"/><circle cx="7" cy="17" r="2"/>'
    '<path d="M9 17h6"/><circle cx="17" cy="17" r="2"/>'
)
ICONS["activity"] = (
    '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36'
    'A2 2 0 0 1 4.49 12H2"/>'
)


def icon(name: str, size: str = "1rem") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" '
        f'style="width:{size};height:{size}" fill="none" stroke="currentColor" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>'
    )


def _calendar_icon_uri(theme: str) -> str:
    stroke = rgb(theme, "muted").replace(" ", "")
    svg = (
        f"<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' "
        f"stroke='{stroke}' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>"
        "<rect width='18' height='18' x='3' y='4' rx='2' ry='2'/><line x1='16' x2='16' y1='2' y2='6'/>"
        "<line x1='8' x2='8' y1='2' y2='6'/><line x1='3' x2='21' y1='10' y2='10'/></svg>"
    )
    return "url(\"data:image/svg+xml," + svg.replace("<", "%3C").replace(">", "%3E") + "\")"


# --------------------------------------------------------------------------------------------------
# CSS
# --------------------------------------------------------------------------------------------------
_CSS = r"""
@import url("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&display=swap");
/*VARS*/
html{font-size:15px !important;accent-color:rgb(var(--accent));scrollbar-color:rgb(var(--line)) transparent;scrollbar-width:thin}
html,body,.stApp{background:rgb(var(--canvas)) !important;color:rgb(var(--ink))}
.stApp{font-variant-numeric:tabular-nums;text-wrap:pretty}
.stApp,.stApp button,.stApp input,.stApp textarea,.stApp label,.stApp p,.stApp li,
[data-testid="stPopoverBody"],[data-baseweb="popover"]{font-family:"Inter","Inter Variable",system-ui,"Segoe UI",sans-serif}
.mono{font-family:"JetBrains Mono","JetBrains Mono Variable",ui-monospace,Menlo,monospace !important}
::selection{background:rgb(var(--tech)/.25);color:rgb(var(--ink))}
.stApp :focus-visible{outline:2px solid rgb(var(--tech)) !important;outline-offset:2px}
::-webkit-scrollbar{width:10px;height:10px}
::-webkit-scrollbar-thumb{background:rgb(var(--line));border-radius:8px;border:2px solid rgb(var(--canvas))}

/* ---- chrome bawaan Streamlit ---- */
#MainMenu,footer,[data-testid="stDecoration"],[data-testid="stToolbar"],[data-testid="stStatusWidget"],.stDeployButton{display:none !important}
header[data-testid="stHeader"]{background:transparent !important}
[data-testid="stElementContainer"]:has(style),.element-container:has(style){display:none !important}

/* ---- AppShell: sidebar 256px + konten max 1280px ---- */
[data-testid="stSidebar"]{background:rgb(var(--surface)) !important;border-right:1px solid rgb(var(--line))}
[data-testid="stSidebar"][aria-expanded="true"]{width:256px !important;min-width:256px !important;max-width:256px !important}
[data-testid="stSidebarHeader"]{padding:.5rem 1rem 0 !important;min-height:0 !important;height:auto !important}
[data-testid="stSidebarUserContent"]{padding:1rem !important}
[data-testid="stSidebarUserContent"]>[data-testid="stVerticalBlock"],
[data-testid="stSidebarContent"] [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"]:first-child{min-height:calc(100vh - 5rem)}
.st-key-account,div:has(>.st-key-account){margin-top:auto}
.st-key-account{gap:.5rem !important}
[data-testid="stMainBlockContainer"],.block-container{max-width:1280px !important;width:100%;box-sizing:border-box;margin:0 auto;padding:1.5rem 1rem !important}
@media (min-width:640px){[data-testid="stMainBlockContainer"],.block-container{padding-left:1.5rem !important;padding-right:1.5rem !important}}
@media (min-width:1024px){[data-testid="stMainBlockContainer"],.block-container{padding:2rem !important}}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"]{gap:1.5rem}
[data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"]{gap:1.5rem}

/* ---- sidebar: Brand, NavItems, Account ---- */
.brand{display:flex;align-items:center;gap:.75rem}
.brand svg{width:2.25rem;height:2.25rem;flex:none}
.brand-name{font-size:15px;font-weight:600;line-height:1.25}
.side-top{display:flex;flex-direction:column;gap:2rem}
.nav{display:flex;flex-direction:column;gap:.25rem}
.nav-item{display:flex;min-height:42px;align-items:center;gap:.75rem;border-radius:6px;padding:0 .75rem;font-size:.875rem;font-weight:600;color:rgb(var(--muted))}
.nav-item.active{background:rgb(var(--accent-soft));color:rgb(var(--accent-text))}
.nav-item svg{flex:none}
.account-block{border-top:1px solid rgb(var(--line));padding-top:.75rem}
.acc-name{font-size:.875rem;font-weight:600}
.acc-sub{font-size:12px;color:rgb(var(--muted));margin-top:.125rem;overflow-wrap:anywhere}
.acc-err{font-size:12px;color:rgb(var(--danger));margin-top:.25rem}

/* ---- komponen ---- */
.badge{display:inline-flex;align-items:center;gap:.5rem;font-size:13px;font-weight:600}
.badge .dot{height:.625rem;width:.625rem;flex:none;border-radius:9999px;box-sizing:border-box}
.badge.ok{color:rgb(var(--ok))}.badge.ok .dot{background:rgb(var(--ok))}
.badge.danger{color:rgb(var(--danger))}.badge.danger .dot{background:rgb(var(--danger))}
.badge.warn{color:rgb(var(--warn-text))}.badge.warn .dot{background:rgb(var(--warn))}
.badge.tech{color:rgb(var(--tech-text))}.badge.tech .dot{background:rgb(var(--tech))}
.badge.offline{color:rgb(var(--muted))}.badge.offline .dot{border:2px solid rgb(var(--muted))}

.page-head{display:flex;flex-direction:column;gap:.25rem}
.page-title{font-size:1.5rem;line-height:2rem;font-weight:700;letter-spacing:-.025em;color:rgb(var(--ink))}
.page-sub{font-size:.875rem;line-height:1.25rem;color:rgb(var(--muted))}

.panel{border-radius:8px;border:1px solid rgb(var(--line));background:rgb(var(--surface))}
.panel-head{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:.75rem;border-bottom:1px solid rgb(var(--line));padding:1rem}
.panel-head.start{align-items:flex-start;column-gap:1rem;row-gap:.5rem}
.h3{font-size:1rem;line-height:1.5rem;font-weight:600;color:rgb(var(--ink))}
.sub{margin-top:.125rem;font-size:12px;line-height:1.625;color:rgb(var(--muted))}
.sub.mono{font-size:12px}

.err-panel{display:flex;align-items:center;gap:.75rem;border-color:rgb(var(--danger));background:rgb(var(--danger)/.1);padding:1rem;color:rgb(var(--danger))}
.err-panel svg{width:1.25rem;height:1.25rem;flex:none}
.err-panel span{font-size:.875rem;font-weight:500}
.notice{display:flex;align-items:flex-start;gap:.75rem;padding:1rem;font-size:13px;color:rgb(var(--muted))}
.notice svg{width:1.125rem;height:1.125rem;flex:none;margin-top:.1rem;color:rgb(var(--tech-text))}
.notice strong{color:rgb(var(--ink));font-weight:600}
.notice code{font-family:"JetBrains Mono","JetBrains Mono Variable",ui-monospace,monospace;font-size:12px;color:rgb(var(--tech-text))}

.kpi-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem}
@media (min-width:1024px){.kpi-grid{grid-template-columns:repeat(4,minmax(0,1fr))}}
.kpi{display:flex;flex-direction:column;justify-content:space-between;padding:1rem}
.kpi-top{display:flex;align-items:flex-start;justify-content:space-between;gap:.5rem}
.kpi-title{font-size:13px;font-weight:500;color:rgb(var(--muted))}
.kpi-icon{display:flex;height:2rem;width:2rem;flex:none;align-items:center;justify-content:center;border-radius:6px;border:1px solid}
.kpi-body{margin-top:.75rem}
.kpi-value{font-size:1.5rem;line-height:2rem;font-weight:700;letter-spacing:-.025em;color:rgb(var(--ink))}
.kpi-sub{margin-top:.25rem;font-size:12px;color:rgb(var(--muted))}
.tone-accent{color:rgb(var(--accent-text));border-color:rgb(var(--accent-soft));background:rgb(var(--accent-soft)/.2)}
.tone-danger{color:rgb(var(--danger));border-color:rgb(var(--danger-soft));background:rgb(var(--danger-soft)/.2)}
.tone-warn{color:rgb(var(--warn-text));border-color:rgb(var(--warn-soft));background:rgb(var(--warn-soft)/.2)}
.tone-ok{color:rgb(var(--ok));border-color:rgb(var(--ok-soft));background:rgb(var(--ok-soft)/.2)}

.tbl-scroll{overflow-x:auto}
.data-table{width:100%;border-collapse:collapse;text-align:left;font-size:.875rem;line-height:1.25rem;margin:0 !important}
.data-table th{white-space:nowrap;background:rgb(var(--sunken)/.6) !important;padding:.5rem 1rem !important;font-size:13px !important;font-weight:500 !important;color:rgb(var(--muted)) !important;border:0 !important}
.data-table td{border:0 !important;border-top:1px solid rgb(var(--line)) !important;padding:.75rem 1rem !important;vertical-align:middle;background:transparent !important}
.data-table tbody tr:hover td{background:rgb(var(--sunken)/.4) !important}
.data-table .l{text-align:left}.data-table .r{text-align:right}
.data-table .xs{font-size:.75rem;line-height:1rem}
.data-table .muted{color:rgb(var(--muted))}
.data-table .nowrap{white-space:nowrap}
.data-table .strong{font-weight:600;color:rgb(var(--ink))}
.data-table .medium{font-weight:500;color:rgb(var(--ink))}
.data-table .peak{font-weight:500;color:rgb(var(--warn-text))}
.data-table .empty{padding:1.5rem !important;text-align:center;color:rgb(var(--muted))}

/* ---- FilterBar (container Streamlit ber-key) ---- */
.st-key-filterbar{border:1px solid rgb(var(--line));border-radius:8px;background:rgb(var(--surface));padding:1rem !important;gap:1rem !important}
.st-key-filterbar [data-testid="stHorizontalBlock"]{gap:.75rem}
.st-key-filterbar [data-testid="stVerticalBlock"]{gap:0}
.st-key-presets{border:1px solid rgb(var(--line));border-radius:6px;background:rgb(var(--surface));padding:.25rem !important}
.st-key-presets [data-testid="stHorizontalBlock"]{gap:0 !important}
.st-key-presets .stButton>button{min-height:0 !important;padding:.25rem .625rem !important;border:0 !important;background:transparent !important;color:rgb(var(--muted)) !important;font-size:.75rem !important;font-weight:600 !important;width:100%}
.st-key-presets .stButton>button:hover{background:rgb(var(--sunken)) !important;color:rgb(var(--ink)) !important}
.tz-note{font-size:11px;color:rgb(var(--muted));text-align:right;white-space:nowrap}

/* ---- tombol sekunder (btn btn-secondary btn-sm) ---- */
.stApp .stButton>button,[data-testid="stPopover"]>button{min-height:34px;padding:0 .75rem;border-radius:6px;border:1px solid rgb(var(--line)) !important;background:rgb(var(--surface)) !important;color:rgb(var(--ink)) !important;font-size:13px;font-weight:600;transition:background-color .15s}
.stApp .stButton>button:hover,[data-testid="stPopover"]>button:hover{background:rgb(var(--sunken)) !important;border-color:rgb(var(--line)) !important;color:rgb(var(--ink)) !important}
.stApp .stButton>button p,[data-testid="stPopover"]>button p{color:inherit !important;font-size:inherit !important;font-weight:inherit !important}
[data-testid="stPopover"]>button{font-size:.75rem;font-weight:500}
[data-testid="stPopover"]>button svg,.stApp .stButton>button svg{color:rgb(var(--muted))}

/* ---- ThemeToggle di sidebar ---- */
.st-key-theme_toggle .stButton>button{width:100%;justify-content:flex-start;min-height:40px;border:0 !important;background:transparent !important;color:rgb(var(--muted)) !important;padding:0 .625rem;font-size:.875rem}
.st-key-theme_toggle .stButton>button:hover{background:rgb(var(--sunken)) !important;color:rgb(var(--ink)) !important}

/* ---- rentang tanggal ---- */
.st-key-date_range [data-baseweb="input"],.st-key-date_range [data-baseweb="base-input"]{background:rgb(var(--surface)) !important;border-color:rgb(var(--line)) !important;border-radius:6px !important}
.st-key-date_range [data-baseweb="input"]{border:1px solid rgb(var(--line)) !important;min-height:34px}
.st-key-date_range input{background:__CAL__ no-repeat .75rem center !important;padding-left:2.25rem !important;font-family:"JetBrains Mono","JetBrains Mono Variable",ui-monospace,Menlo,monospace !important;font-size:.75rem !important;color:rgb(var(--ink)) !important;-webkit-text-fill-color:rgb(var(--ink)) !important}
div[data-baseweb="popover"]>div,div[data-baseweb="calendar"],div[data-baseweb="calendar"]>div,div[data-baseweb="calendar"] [role="grid"]{background:rgb(var(--surface)) !important;color:rgb(var(--ink)) !important}
div[data-baseweb="calendar"] button,div[data-baseweb="calendar"] [role="gridcell"],div[data-baseweb="calendar"] [role="columnheader"],div[data-baseweb="calendar"] div{color:inherit}
div[data-baseweb="calendar"] [aria-selected="true"],div[data-baseweb="calendar"] [aria-selected="true"] *{background-color:rgb(var(--accent)) !important;color:rgb(var(--accent-ink)) !important}
div[data-baseweb="menu"],div[data-baseweb="menu"] li{background:rgb(var(--surface)) !important;color:rgb(var(--ink)) !important}

/* ---- dropdown perangkat (popover) ---- */
[data-testid="stPopoverBody"]{background:rgb(var(--surface)) !important;border:1px solid rgb(var(--line)) !important;border-radius:6px !important;width:16rem !important;max-height:15rem !important;overflow-y:auto;padding:.5rem !important;box-shadow:0 10px 15px -3px rgb(0 0 0/.15)}
[data-testid="stPopoverBody"] [data-testid="stVerticalBlock"]{gap:.125rem}
[data-testid="stPopoverBody"] label,[data-testid="stPopoverBody"] label p,[data-testid="stPopoverBody"] p{color:rgb(var(--ink)) !important;font-size:.75rem !important}
[data-testid="stPopoverBody"] code{font-family:"JetBrains Mono","JetBrains Mono Variable",ui-monospace,monospace;font-size:11px;color:rgb(var(--muted)) !important;background:transparent !important;padding:0}
[data-testid="stPopoverBody"] .stButton>button{width:100%;justify-content:flex-start;border:0 !important;background:transparent !important;min-height:30px;font-size:.75rem}
[data-testid="stPopoverBody"] .stButton>button:hover{background:rgb(var(--sunken)) !important}
[data-testid="stPopoverBody"] hr{border-color:rgb(var(--line));margin:.25rem 0}
[data-testid="stCheckbox"] label{color:rgb(var(--ink))}

/* ---- ChartCard (container Streamlit ber-key) ---- */
[class*="st-key-chart_"]{border:1px solid rgb(var(--line));border-radius:8px;background:rgb(var(--surface));gap:0 !important;overflow:hidden}
[class*="st-key-chart_"] [data-testid="stVerticalBlock"]{gap:0}
[class*="st-key-chart_"] [data-testid="stPlotlyChart"]{padding:1rem;box-sizing:border-box}
.chart-empty{display:flex;min-height:300px;align-items:center;justify-content:center;padding:1rem;text-align:center;font-size:.875rem;color:rgb(var(--muted))}
"""


def _minify(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return re.sub(r"\s+", " ", css).strip()


def build_css(theme: str) -> str:
    variables = "".join(f"--{name}:{value};" for name, value in TOKENS[theme].items())
    root = f":root{{{variables}color-scheme:{theme}}}"
    css = _CSS.replace("/*VARS*/", root).replace("__CAL__", _calendar_icon_uri(theme))
    return f"<style>{_minify(css)}</style>"


# --------------------------------------------------------------------------------------------------
# Potongan HTML
# --------------------------------------------------------------------------------------------------
def brand_mark() -> str:
    return (
        '<svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="rgb(var(--accent))"/>'
        '<path d="M10 27 14 5M22 27 18 5" fill="none" stroke="rgb(var(--accent-ink))" stroke-width="2.4" '
        'stroke-linecap="round"/><path d="M16 8v3M16 15v3M16 22v3" fill="none" stroke="rgb(var(--accent-ink))" '
        'stroke-width="2.4" stroke-linecap="round"/></svg>'
    )


def sidebar_top_html() -> str:
    return (
        '<div class="side-top">'
        f'<div class="brand" title="{esc(APP_NAME_FULL)}">{brand_mark()}<div class="brand-name">{esc(APP_NAME_SHORT)}</div></div>'
        '<nav class="nav" aria-label="Navigasi utama">'
        f'<div class="nav-item active" aria-current="page">{icon("bar-chart", "18px")}Analisis</div>'
        "</nav></div>"
    )


def status_badge(tone: str, text: str) -> str:
    return f'<span class="badge {tone}"><span class="dot" aria-hidden="true"></span>{esc(text)}</span>'


def account_html(
    connected: bool, broker: str, online: int, total: int, last_message: str, error: str = ""
) -> str:
    badge = status_badge("ok", "Terhubung ke broker") if connected else status_badge("danger", "Tidak terhubung")
    err = f'<div class="acc-err">{esc(error)}</div>' if error and not connected else ""
    return (
        '<div class="account-block">'
        f'<div class="acc-name">{badge}</div>'
        f'<div class="acc-sub mono">{esc(broker)}</div>'
        f'<div class="acc-sub">{online}/{total} perangkat online · pesan terakhir {esc(last_message)}</div>'
        f"{err}</div>"
    )


def page_header_html() -> str:
    return (
        '<header class="page-head"><div class="page-title" role="heading" aria-level="1">Analisis &amp; Riwayat Pelanggaran</div>'
        '<div class="page-sub">Pantau riwayat parkir liar / PKL di bahu jalan dan evaluasi respon penanganan pelanggaran</div></header>'
    )


def error_html(message: str) -> str:
    return f'<div class="panel err-panel" role="alert">{icon("alert-triangle")}<span>{esc(message)}</span></div>'


def notice_html(title: str, body_html: str) -> str:
    """body_html harus sudah di-escape oleh pemanggil."""
    return f'<div class="panel notice">{icon("info")}<div><strong>{esc(title)}</strong> {body_html}</div></div>'


def tz_note_html() -> str:
    return '<div class="tz-note">Zona Waktu: WIB (Jakarta)</div>'


def kpi_card(title: str, value: str, subtitle: str, icon_name: str, tone: str) -> str:
    return (
        '<div class="panel kpi"><div class="kpi-top">'
        f'<span class="kpi-title">{esc(title)}</span>'
        f'<div class="kpi-icon tone-{tone}">{icon(icon_name)}</div></div>'
        f'<div class="kpi-body"><div class="kpi-value mono">{esc(value)}</div>'
        f'<div class="kpi-sub">{esc(subtitle)}</div></div></div>'
    )


def kpi_grid_html(summary: dict) -> str:
    terbuka = summary["alert_terbuka"]
    median = summary["median_waktu_penanganan_menit"]
    cards = [
        kpi_card("Total Alert", fmt.format_number(summary["total_alert"]), "Pelanggaran terdeteksi", "bell", "accent"),
        kpi_card(
            "Alert Terbuka", fmt.format_number(terbuka),
            "Perlu tindakan petugas" if terbuka > 0 else "Semua lokasi aman",
            "alert-circle", "danger" if terbuka > 0 else "ok",
        ),
        kpi_card("% Selesai", fmt.format_percent(summary["persen_selesai"]), "Tingkat respon petugas", "check-circle", "ok"),
        kpi_card(
            "Median Waktu Penanganan", fmt.format_minutes(median) if median is not None else "-",
            "Kecepatan penanganan", "clock", "warn",
        ),
    ]
    return f'<section class="kpi-grid" aria-label="Ringkasan KPI">{"".join(cards)}</section>'


def chart_header_html(title: str, subtitle: str) -> str:
    return (
        '<header class="panel-head start" style="border-radius:0"><div style="min-width:0;flex:1 1 0%">'
        f'<div class="h3">{esc(title)}</div><div class="sub mono" title="{esc(subtitle)}">{esc(subtitle)}</div>'
        "</div></header>"
    )


def chart_empty_html(message: str = "Belum ada data untuk periode dan filter ini.") -> str:
    return f'<div class="chart-empty">{esc(message)}</div>'


def _table_panel(label: str, title: str, subtitle: str, sub_mono: bool, head: str, body: str) -> str:
    sub = f'<div class="sub{" mono" if sub_mono else ""}">{esc(subtitle)}</div>'
    return (
        f'<section class="panel" aria-label="{esc(label)}">'
        f'<header class="panel-head"><div><div class="h3">{esc(title)}</div>{sub}</div></header>'
        f'<div class="tbl-scroll" role="region" aria-label="{esc(label)}" tabindex="0">'
        f'<table class="data-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></section>'
    )


def summary_table_html(locations: list[dict]) -> str:
    head = (
        '<th class="l">Lokasi</th><th class="l">Koordinat GPS</th><th class="r">Total Alert</th>'
        '<th class="r">Alert Terbuka</th><th class="r">Median Penanganan</th><th class="r">Jam Puncak</th>'
    )
    if not locations:
        body = '<tr><td colspan="6" class="empty">Tidak ada data untuk lokasi terpilih.</td></tr>'
    else:
        rows = []
        for loc in locations:
            terbuka = (
                f'<span style="font-weight:700;color:rgb(var(--danger))">{loc["terbuka"]}</span>'
                if loc["terbuka"] > 0
                else '<span style="font-weight:500;color:rgb(var(--ok))">0</span>'
            )
            median = loc["median_penanganan_menit"]
            peak = loc["jam_puncak"]
            rows.append(
                "<tr>"
                f'<td class="l strong">{esc(loc["lokasi"])}</td>'
                f'<td class="l mono xs muted">{esc(loc["koordinat"])}</td>'
                f'<td class="r mono">{fmt.format_number(loc["alert"])}</td>'
                f'<td class="r mono">{terbuka}</td>'
                f'<td class="r mono">{fmt.format_minutes(median) if median is not None else "-"}</td>'
                f'<td class="r mono peak">{"Pukul %02d:00 WIB" % peak if peak is not None else "-"}</td>'
                "</tr>"
            )
        body = "".join(rows)
    return _table_panel(
        "Tabel Ringkasan per Lokasi", "Ringkasan per Lokasi", fmt.format_location_subtitle(locations), True, head, body
    )


def _detected_cell(a) -> str:
    if not a.label:
        return '<span class="muted">-</span>'
    conf = f' <span class="muted">({fmt.format_percent(a.score * 100)})</span>' if a.score is not None else ""
    return f'<span style="font-weight:600">{esc(fmt.label_id(a.label))}</span>{conf}'


def recent_alerts_html(incidents: list, device_names: dict[str, str]) -> str:
    head = (
        '<th class="l">Waktu (WIB)</th><th class="l">Lokasi</th><th class="l">Unit</th><th class="l">Tipe</th>'
        '<th class="l">Terdeteksi</th><th class="r">Pengulangan</th><th class="l">Status</th>'
    )
    if not incidents:
        body = '<tr><td colspan="7" class="empty" style="padding:2rem !important">Belum ada riwayat alert yang tercatat.</td></tr>'
    else:
        rows = []
        for a in incidents:
            status = status_badge("ok", "Selesai") if a.is_resolved else status_badge("danger", "Terbuka")
            rows.append(
                "<tr>"
                f'<td class="l mono xs muted nowrap">{esc(fmt.format_wib_datetime(a.created_at))}</td>'
                f'<td class="l strong">{esc(device_names.get(a.device_id, a.device_id))}</td>'
                f'<td class="l mono xs">Sensor {a.unit_id}</td>'
                f'<td class="l medium">{esc(a.event_name or a.alert_type)}</td>'
                f'<td class="l">{_detected_cell(a)}</td>'
                f'<td class="r mono xs">{fmt.format_number(a.occurrences)}x</td>'
                f'<td class="l">{status}</td>'
                "</tr>"
            )
        body = "".join(rows)
    return _table_panel(
        "Tabel Alert Terbaru", "Alert Terbaru (50 Kejadian Terakhir)",
        "Riwayat insiden deteksi kendaraan / PKL terparkir di bahu jalan", False, head, body,
    )


def alarm_banner_html(res: dict, ago: str) -> str:
    """Banner saat alarm true: apa yang dideteksi model (label, keyakinan, durasi, skor tiap kelas)."""
    score = res.get("score")
    conf = f' <span class="mono" style="font-weight:500">({fmt.format_percent(score * 100)})</span>' if score is not None else ""
    durasi = res.get("durasi")
    dur = fmt.format_minutes(durasi / 60) if durasi else "-"
    scores = sorted((res.get("scores") or {}).items(), key=lambda kv: -kv[1])
    chips = " · ".join(f"{esc(fmt.label_id(k))} {fmt.format_percent(v * 100)}" for k, v in scores)
    return (
        '<div class="panel" role="alert" style="display:flex;gap:.75rem;align-items:flex-start;padding:1rem 1.25rem;'
        'border-color:rgb(var(--danger));background:rgb(var(--danger-soft));color:rgb(var(--ink))">'
        f'<span style="color:rgb(var(--danger));flex:none;margin-top:.125rem">{icon("alert-triangle", "1.25rem")}</span>'
        '<div style="min-width:0"><div style="font-weight:700;color:rgb(var(--danger))">ALARM AKTIF: parkir liar terdeteksi</div>'
        f'<div style="font-size:1.125rem;font-weight:600;margin-top:.25rem">Terdeteksi: {esc(fmt.label_id(res.get("label")))}{conf}</div>'
        f'<div style="font-size:13px;color:rgb(var(--muted));margin-top:.25rem">Durasi {esc(dur)} · diperbarui {esc(ago)}'
        f'{" · skor kelas: " + chips if chips else ""}</div></div></div>'
    )


def detection_kpi_grid_html(det: dict) -> str:
    score = det["rata_skor_kendaraan"]
    durasi = det["durasi_maks_detik"]
    alarm = det["sampel_alarm"]
    cards = [
        kpi_card("Sampel Klasifikasi", fmt.format_number(det["total_sampel"]), "Pesan topik hasil tersimpan", "activity", "accent"),
        kpi_card(
            "% Kendaraan", fmt.format_percent(det["persen_kendaraan"]),
            f'{fmt.format_number(det["sampel_kendaraan"])} sampel mobil / motor', "car", "warn",
        ),
        kpi_card(
            "Rata-rata Keyakinan", fmt.format_percent(score * 100) if score is not None else "-",
            "Skor model pada kendaraan", "bar-chart", "ok",
        ),
        kpi_card(
            "Sampel Alarm", fmt.format_number(alarm),
            f"Durasi maks {fmt.format_minutes(durasi / 60) if durasi else '-'}", "bell", "danger" if alarm else "ok",
        ),
    ]
    return f'<section class="kpi-grid" aria-label="Ringkasan klasifikasi">{"".join(cards)}</section>'


def detection_table_html(per_label: list[dict]) -> str:
    head = (
        '<th class="l">Label</th><th class="r">Sampel</th><th class="l">Proporsi</th>'
        '<th class="r">Rata-rata Keyakinan</th><th class="r">Rentang Keyakinan</th><th class="r">Sampel Alarm</th>'
    )
    if not per_label:
        body = '<tr><td colspan="6" class="empty">Belum ada pesan hasil pada periode ini.</td></tr>'
    else:
        rows = []
        for r in per_label:
            pct = r["persen"]
            bar = (
                '<div style="display:flex;align-items:center;gap:.5rem;min-width:9rem">'
                '<div style="flex:1;height:6px;border-radius:9999px;background:rgb(var(--sunken))">'
                f'<div style="width:{pct}%;height:100%;border-radius:9999px;background:rgb(var(--accent))"></div></div>'
                f'<span class="mono xs">{fmt.format_percent(pct)}</span></div>'
            )

            def p(v):
                return fmt.format_percent(v * 100) if v is not None else "-"

            rows.append(
                "<tr>"
                f'<td class="l strong">{esc(r["nama"])}</td>'
                f'<td class="r mono">{fmt.format_number(r["sampel"])}</td>'
                f'<td class="l">{bar}</td>'
                f'<td class="r mono">{p(r["rata_skor"])}</td>'
                f'<td class="r mono xs muted">{p(r["skor_min"])} - {p(r["skor_maks"])}</td>'
                f'<td class="r mono">{fmt.format_number(r["alarm"])}</td>'
                "</tr>"
            )
        body = "".join(rows)
    return _table_panel(
        "Tabel Analisis Klasifikasi", "Analisis Klasifikasi (topik hasil)",
        "Komposisi label dan keyakinan model dari pesan hasil tiap ~2 dtk (satuan: sampel tersimpan)", False, head, body,
    )
