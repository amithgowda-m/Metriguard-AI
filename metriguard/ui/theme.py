"""Visual language for the application.

The interface is meant to read as a modern enforcement console rather than a
generic Streamlit prototype: a deep institutional teal, a saffron accent used
sparingly, dense information cards, and status colour used consistently for
severity and verdict everywhere.
"""

from __future__ import annotations

import streamlit as st

BRAND = "#0E4749"
BRAND_LIGHT = "#16676A"
BRAND_DARK = "#082E30"
ACCENT = "#E0A100"
INK = "#0F172A"
MUTED = "#5B6472"
SURFACE = "#FFFFFF"
CANVAS = "#F3F5F7"
BORDER = "#E2E7ED"

SEVERITY_COLORS = {
    "CRITICAL": "#B3261E",
    "HIGH": "#D9480F",
    "MEDIUM": "#B88400",
    "LOW": "#2F6F4E",
    "INFO": "#5B6068",
}

VERDICT_COLORS = {
    "COMPLIANT": "#1F7A4D",
    "NON_COMPLIANT": "#B3261E",
    "REVIEW_REQUIRED": "#B88400",
    "INCONCLUSIVE": "#5B6472",
}

RESULT_COLORS = {
    "PASS": "#1F7A4D",
    "FAIL": "#B3261E",
    "WARNING": "#B88400",
    "REQUIRES_HUMAN_REVIEW": "#8A5A00",
    "NOT_APPLICABLE": "#8A9099",
}

STATUS_COLORS = {
    "AI_FLAGGED": "#D9480F",
    "UNDER_REVIEW": "#B88400",
    "CONFIRMED": "#B3261E",
    "DISMISSED": "#6B7280",
    "REQUIRES_FIELD_VERIFICATION": "#1D4ED8",
}

#: Plotly categorical sequence, derived from the institutional palette.
CHART_SEQUENCE = [
    "#0E4749", "#E0A100", "#1F7A4D", "#B3261E",
    "#1D4ED8", "#D9480F", "#6D6875", "#0891B2",
]


_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600&display=swap');

:root {{
    --mg-brand: {BRAND};
    --mg-brand-light: {BRAND_LIGHT};
    --mg-brand-dark: {BRAND_DARK};
    --mg-accent: {ACCENT};
    --mg-ink: {INK};
    --mg-muted: {MUTED};
    --mg-border: {BORDER};
    --mg-canvas: {CANVAS};
    --mg-radius: 14px;
    --mg-shadow: 0 1px 2px rgba(15,23,42,.04), 0 4px 14px rgba(15,23,42,.05);
    --mg-shadow-hover: 0 2px 4px rgba(15,23,42,.06), 0 12px 28px rgba(15,23,42,.10);
    --mg-font: 'Plus Jakarta Sans', system-ui, -apple-system, 'Segoe UI', sans-serif;
    --mg-mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
}}

html, body, .stApp, .stMarkdown, button, input, textarea, select,
[data-testid="stWidgetLabel"], [data-baseweb] {{ font-family: var(--mg-font) !important; }}
.material-icons, [data-testid="stIconMaterial"], .material-symbols-rounded {{
    font-family: 'Material Symbols Rounded' !important;
}}

.stApp {{
    background:
        radial-gradient(1200px 520px at 100% -10%, rgba(22,103,106,.07), transparent 60%),
        radial-gradient(900px 420px at -10% 0%, rgba(224,161,0,.05), transparent 55%),
        {CANVAS};
}}

/* Tighten Streamlit's default vertical rhythm - this is a dense tool. */
.block-container {{ padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1440px; }}

h1, h2, h3, h4, h5 {{ color: {INK}; letter-spacing: -0.018em; font-family: var(--mg-font) !important; }}
h1 {{ font-size: 1.75rem !important; font-weight: 800 !important; }}
h2 {{ font-size: 1.26rem !important; font-weight: 750 !important; }}
h3 {{ font-size: 1.06rem !important; font-weight: 700 !important; }}

/* ---------- Masthead ---------- */
.mg-masthead {{
    position: relative; overflow: hidden;
    background:
        linear-gradient(120deg, rgba(8,46,48,.96) 0%, rgba(14,71,73,.94) 55%, rgba(22,103,106,.92) 100%),
        repeating-linear-gradient(90deg, rgba(255,255,255,.05) 0 1px, transparent 1px 34px),
        repeating-linear-gradient(0deg, rgba(255,255,255,.05) 0 1px, transparent 1px 34px);
    color: #fff; border-radius: 18px; padding: 22px 28px; margin-bottom: 18px;
    box-shadow: 0 14px 34px rgba(8,46,48,.22);
}}
.mg-masthead::after {{
    content: ""; position: absolute; right: -60px; top: -80px; width: 280px; height: 280px;
    background: radial-gradient(circle, rgba(224,161,0,.35), transparent 65%);
    pointer-events: none;
}}
.mg-masthead h1 {{ color: #fff !important; margin: 0 0 4px 0; font-size: 1.62rem !important; }}
.mg-masthead p {{ margin: 0; color: rgba(255,255,255,.84); font-size: .92rem; max-width: 880px; }}
.mg-masthead .mg-meta {{ margin-top: 13px; display: flex; gap: 8px; flex-wrap: wrap; position: relative; z-index: 1; }}
.mg-masthead .mg-meta span {{
    background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.22);
    border-radius: 999px; padding: 3px 12px; font-size: .74rem; font-weight: 600;
    letter-spacing: .02em; backdrop-filter: blur(4px);
}}

/* ---------- Cards ---------- */
.mg-card {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: var(--mg-radius);
    padding: 16px 18px; height: 100%; box-shadow: var(--mg-shadow);
    transition: box-shadow .18s ease, transform .18s ease;
}}
.mg-card:hover {{ box-shadow: var(--mg-shadow-hover); }}
.mg-card--accent {{ border-left: 4px solid {ACCENT}; }}

.mg-metric {{
    position: relative; overflow: hidden;
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: var(--mg-radius);
    padding: 15px 17px; height: 100%; box-shadow: var(--mg-shadow);
    transition: transform .18s ease, box-shadow .18s ease;
}}
.mg-metric::before {{
    content: ""; position: absolute; inset: 0 0 auto 0; height: 3px;
    background: var(--mg-metric-color, {BRAND});
}}
.mg-metric::after {{
    content: ""; position: absolute; right: -28px; bottom: -28px; width: 90px; height: 90px;
    border-radius: 50%; background: var(--mg-metric-color, {BRAND}); opacity: .06;
}}
.mg-metric:hover {{ transform: translateY(-2px); box-shadow: var(--mg-shadow-hover); }}
.mg-metric .mg-metric-value {{
    font-size: 1.9rem; font-weight: 800; line-height: 1.1; color: {INK};
    font-variant-numeric: tabular-nums; letter-spacing: -.02em;
}}
.mg-metric .mg-metric-label {{
    font-size: .7rem; font-weight: 700; text-transform: uppercase;
    letter-spacing: .08em; color: {MUTED}; margin-top: 4px;
}}
.mg-metric .mg-metric-help {{ font-size: .75rem; color: {MUTED}; margin-top: 6px; }}
.mg-metric .mg-metric-icon {{
    position: absolute; right: 14px; top: 12px; font-size: 1.15rem; opacity: .85;
}}

/* ---------- Badges ---------- */
.mg-badge {{
    display: inline-block; padding: 2px 10px; border-radius: 999px;
    font-size: .68rem; font-weight: 750; letter-spacing: .05em;
    text-transform: uppercase; color: #fff; white-space: nowrap;
}}
.mg-badge--outline {{ background: transparent !important; border: 1px solid currentColor; }}
.mg-chip {{
    display: inline-block; padding: 3px 10px; border-radius: 8px; font-size: .74rem;
    font-weight: 600; background: #EEF2F5; color: {INK}; border: 1px solid {BORDER};
    margin: 0 5px 5px 0;
}}

/* ---------- Verdict banner with score ring ---------- */
.mg-verdict {{
    position: relative; overflow: hidden;
    border-radius: 18px; padding: 18px 24px; color: #fff; margin-bottom: 4px;
    display: flex; align-items: center; justify-content: space-between; gap: 20px;
    box-shadow: 0 14px 30px rgba(15,23,42,.16);
}}
.mg-verdict::after {{
    content: ""; position: absolute; inset: 0;
    background: linear-gradient(110deg, rgba(255,255,255,.10), transparent 45%);
    pointer-events: none;
}}
.mg-verdict .mg-verdict-label {{
    font-size: 1.6rem; font-weight: 800; letter-spacing: -.01em; line-height: 1.1;
}}
.mg-verdict .mg-verdict-kicker {{
    font-size: .7rem; font-weight: 700; letter-spacing: .14em; text-transform: uppercase;
    opacity: .78; margin-bottom: 4px;
}}
.mg-verdict .mg-verdict-sub {{ font-size: .83rem; opacity: .92; margin-top: 5px; }}
.mg-verdict .mg-verdict-score {{
    font-size: 2.4rem; font-weight: 800; line-height: 1; font-variant-numeric: tabular-nums;
}}
.mg-verdict .mg-verdict-score small {{ font-size: .8rem; font-weight: 600; opacity: .85; }}
.mg-ring {{
    --p: 50; --c: #fff;
    width: 104px; height: 104px; border-radius: 50%; flex: none; position: relative;
    background: conic-gradient(var(--c) calc(var(--p) * 1%), rgba(255,255,255,.18) 0);
    display: grid; place-items: center;
    animation: mg-ring-in .9s cubic-bezier(.2,.8,.2,1);
}}
.mg-ring::before {{
    content: ""; position: absolute; inset: 9px; border-radius: 50%;
    background: rgba(0,0,0,.18); backdrop-filter: blur(2px);
}}
.mg-ring span {{
    position: relative; font-size: 1.75rem; font-weight: 800; font-variant-numeric: tabular-nums;
    line-height: 1; text-align: center;
}}
.mg-ring span small {{ display: block; font-size: .62rem; font-weight: 700; opacity: .8; letter-spacing: .08em; margin-top: 3px; }}
@keyframes mg-ring-in {{ from {{ transform: scale(.85) rotate(-30deg); opacity: 0; }} to {{ transform: none; opacity: 1; }} }}

/* ---------- Declaration checklist ---------- */
.mg-decl {{
    display: flex; align-items: flex-start; gap: 11px; padding: 10px 13px;
    border: 1px solid {BORDER}; border-radius: 11px; background: {SURFACE};
    margin-bottom: 7px; transition: border-color .15s ease, transform .15s ease;
}}
.mg-decl:hover {{ border-color: #C8D1DB; transform: translateX(2px); }}
.mg-decl .mg-decl-icon {{
    font-weight: 800; font-size: .85rem; width: 24px; height: 24px; flex: none;
    border-radius: 7px; display: grid; place-items: center;
    background: color-mix(in srgb, currentColor 12%, transparent);
}}
.mg-decl .mg-decl-name {{ font-weight: 700; font-size: .84rem; color: {INK}; }}
.mg-decl .mg-decl-value {{ font-size: .8rem; color: {MUTED}; word-break: break-word; }}

/* ---------- Evidence chain ---------- */
.mg-chain {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 6px 0 12px 0; }}
.mg-chain .mg-chain-step {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 5px 11px; font-size: .72rem; font-weight: 700; color: {INK};
}}
.mg-chain .mg-chain-step.is-active {{
    background: linear-gradient(120deg, {BRAND}, {BRAND_LIGHT}); border-color: {BRAND}; color: #fff;
    box-shadow: 0 4px 12px rgba(14,71,73,.25);
}}
.mg-chain .mg-chain-arrow {{ color: #A3ACB8; font-size: .8rem; }}

/* ---------- Pipeline stepper (live analysis) ---------- */
.mg-stepper {{ display: grid; grid-template-columns: repeat(var(--n, 6), 1fr); gap: 8px; margin: 6px 0 4px 0; }}
.mg-step {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; padding: 10px 12px;
    position: relative; overflow: hidden;
}}
.mg-step .mg-step-k {{ font-size: .64rem; font-weight: 800; letter-spacing: .12em; color: {MUTED}; text-transform: uppercase; }}
.mg-step .mg-step-t {{ font-size: .82rem; font-weight: 700; color: {INK}; margin-top: 2px; }}
.mg-step .mg-step-d {{ font-size: .7rem; color: {MUTED}; margin-top: 2px; }}
.mg-step.is-done {{ border-color: #BFE0CC; background: #F2FAF5; }}
.mg-step.is-done .mg-step-k {{ color: #1F7A4D; }}
.mg-step.is-run {{ border-color: {BRAND_LIGHT}; }}
.mg-step.is-run::after {{
    content: ""; position: absolute; left: -40%; bottom: 0; height: 3px; width: 40%;
    background: linear-gradient(90deg, transparent, {ACCENT}, transparent);
    animation: mg-scan 1.1s linear infinite;
}}
@keyframes mg-scan {{ to {{ left: 100%; }} }}

/* ---------- Landing ---------- */
.mg-hero {{
    position: relative; overflow: hidden; border-radius: 22px; padding: 38px 38px 32px 38px;
    color: #fff;
    background:
        radial-gradient(600px 300px at 85% 10%, rgba(224,161,0,.30), transparent 60%),
        linear-gradient(135deg, {BRAND_DARK} 0%, {BRAND} 50%, {BRAND_LIGHT} 100%);
    box-shadow: 0 24px 50px rgba(8,46,48,.28);
}}
.mg-hero::before {{
    content: ""; position: absolute; inset: 0; opacity: .5;
    background:
        repeating-linear-gradient(90deg, rgba(255,255,255,.05) 0 1px, transparent 1px 40px),
        repeating-linear-gradient(0deg, rgba(255,255,255,.05) 0 1px, transparent 1px 40px);
    mask-image: linear-gradient(180deg, #000 20%, transparent 95%);
}}
.mg-hero > * {{ position: relative; }}
.mg-hero .mg-eyebrow {{
    display: inline-flex; align-items: center; gap: 8px; font-size: .72rem; font-weight: 800;
    letter-spacing: .14em; text-transform: uppercase; color: #FFE7A8;
    background: rgba(224,161,0,.14); border: 1px solid rgba(224,161,0,.35);
    padding: 5px 12px; border-radius: 999px;
}}
.mg-hero h1 {{
    color: #fff !important; font-size: 2.45rem !important; line-height: 1.08; margin: 16px 0 10px 0;
    letter-spacing: -.03em;
}}
.mg-hero h1 em {{ font-style: normal; color: #FFD166; }}
.mg-hero p.mg-lede {{ font-size: 1.02rem; color: rgba(255,255,255,.86); max-width: 620px; margin: 0; line-height: 1.55; }}
.mg-hero .mg-stats {{ display: flex; gap: 26px; margin-top: 24px; flex-wrap: wrap; }}
.mg-hero .mg-stats div b {{ display: block; font-size: 1.55rem; font-weight: 800; letter-spacing: -.02em; }}
.mg-hero .mg-stats div span {{ font-size: .74rem; color: rgba(255,255,255,.75); font-weight: 600; }}

.mg-scan-card {{
    position: relative; margin-top: 22px; background: rgba(255,255,255,.96); color: {INK};
    border-radius: 14px; padding: 14px 16px; font-family: var(--mg-mono); font-size: .74rem;
    line-height: 1.75; overflow: hidden; box-shadow: 0 10px 30px rgba(0,0,0,.25);
}}
.mg-scan-card::after {{
    content: ""; position: absolute; left: 0; right: 0; height: 36px; top: -40px;
    background: linear-gradient(180deg, transparent, rgba(224,161,0,.35), transparent);
    animation: mg-scanline 3.2s ease-in-out infinite;
}}
@keyframes mg-scanline {{ 0% {{ top: -40px; }} 100% {{ top: 110%; }} }}
.mg-scan-card .ok {{ color: #1F7A4D; font-weight: 700; }}
.mg-scan-card .bad {{ color: #B3261E; font-weight: 700; }}
.mg-scan-card .rv {{ color: #8A5A00; font-weight: 700; }}

.mg-feature {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 16px; padding: 16px 17px;
    height: 100%; box-shadow: var(--mg-shadow); transition: transform .18s ease, box-shadow .18s ease;
}}
.mg-feature:hover {{ transform: translateY(-3px); box-shadow: var(--mg-shadow-hover); }}
.mg-feature .mg-feature-icon {{
    width: 38px; height: 38px; border-radius: 11px; display: grid; place-items: center;
    font-size: 1.15rem; background: linear-gradient(135deg, #E6F0F0, #FFF4D6); margin-bottom: 10px;
}}
.mg-feature .mg-feature-title {{ font-weight: 800; font-size: .92rem; color: {INK}; }}
.mg-feature .mg-feature-body {{ font-size: .8rem; color: {MUTED}; margin-top: 4px; line-height: 1.5; }}
.mg-feature .mg-new {{
    display: inline-block; font-size: .6rem; font-weight: 800; letter-spacing: .1em; color: #7A5600;
    background: #FFF1C7; border: 1px solid #F3D57A; border-radius: 6px; padding: 1px 6px; margin-left: 6px;
    vertical-align: middle;
}}

.mg-signin {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 20px; padding: 22px 22px 8px 22px;
    box-shadow: var(--mg-shadow-hover);
}}

/* ---------- Gallery ---------- */
.mg-gcard {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; padding: 10px 12px;
    box-shadow: var(--mg-shadow); margin-bottom: 4px;
}}
.mg-gcard .mg-gtitle {{ font-weight: 750; font-size: .82rem; color: {INK}; line-height: 1.25;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; min-height: 2.1em; }}
.mg-gcard .mg-gmeta {{ font-size: .7rem; color: {MUTED}; margin-top: 4px; }}

/* ---------- Misc ---------- */
.mg-note {{
    background: #FFF8E6; border: 1px solid #F0DFA8; border-left: 4px solid {ACCENT};
    border-radius: 11px; padding: 11px 14px; font-size: .82rem; color: #5A4A12;
}}
.mg-insight {{
    background: linear-gradient(135deg, #F0F7F7, #FFFFFF); border: 1px solid #CFE3E3;
    border-radius: 14px; padding: 13px 15px; font-size: .82rem; color: {INK}; height: 100%;
}}
.mg-insight b.k {{ display: block; font-size: .66rem; letter-spacing: .12em; text-transform: uppercase; color: {BRAND_LIGHT}; margin-bottom: 4px; }}
.mg-legal {{
    background: #F7F8FA; border: 1px solid {BORDER}; border-radius: 11px;
    padding: 11px 14px; font-size: .76rem; color: {MUTED}; line-height: 1.55;
}}
.mg-rule-ref {{
    font-family: var(--mg-mono) !important; font-size: .74rem; color: {BRAND}; font-weight: 600;
}}
.mg-diff-old {{ background: #FDECEC; color: #8C1D18; text-decoration: line-through; border-radius: 5px; padding: 1px 5px; font-family: var(--mg-mono); font-size: .76rem; }}
.mg-diff-new {{ background: #E7F5EC; color: #145C38; border-radius: 5px; padding: 1px 5px; font-family: var(--mg-mono); font-size: .76rem; font-weight: 600; }}

/* ---------- Streamlit widget polish ---------- */
div[data-testid="stMetricValue"] {{ font-size: 1.6rem; }}
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
    border-radius: 11px !important; font-weight: 650 !important; transition: all .15s ease !important;
    border: 1px solid {BORDER} !important;
}}
.stButton > button:hover, .stDownloadButton > button:hover {{ transform: translateY(-1px); box-shadow: 0 6px 16px rgba(15,23,42,.10); }}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"],
.stDownloadButton > button[kind="primary"] {{
    background: linear-gradient(120deg, {BRAND} 0%, {BRAND_LIGHT} 100%) !important;
    border: 1px solid {BRAND} !important; color: #fff !important;
    box-shadow: 0 6px 16px rgba(14,71,73,.25);
}}
.stButton > button[kind="primary"]:hover {{ box-shadow: 0 10px 22px rgba(14,71,73,.32); }}

/* Sidebar: dark institutional rail */
section[data-testid="stSidebar"] {{
    background: linear-gradient(180deg, {BRAND_DARK} 0%, #0B3A3C 60%, #0A3234 100%);
    border-right: none;
}}
section[data-testid="stSidebar"] * {{ color: rgba(255,255,255,.86); }}
section[data-testid="stSidebar"] .block-container {{ padding-top: 1.1rem; }}
section[data-testid="stSidebar"] hr {{ border-color: rgba(255,255,255,.12) !important; }}
section[data-testid="stSidebar"] [data-testid="stSidebarNavSeparator"] {{ border-color: rgba(255,255,255,.12); }}
section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"],
section[data-testid="stSidebar"] header span {{
    color: #FFD166 !important; font-size: .68rem !important; font-weight: 800 !important;
    letter-spacing: .14em; text-transform: uppercase;
}}
section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {{
    border-radius: 10px; margin: 1px 0; transition: background .15s ease;
}}
section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover {{ background: rgba(255,255,255,.08); }}
section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] {{
    background: rgba(255,255,255,.14); box-shadow: inset 3px 0 0 {ACCENT};
}}
section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] span {{ color: #fff !important; font-weight: 600; }}
section[data-testid="stSidebar"] .stButton > button {{
    background: rgba(255,255,255,.08) !important; border: 1px solid rgba(255,255,255,.18) !important;
    color: #fff !important;
}}
section[data-testid="stSidebar"] .stButton > button:hover {{ background: rgba(255,255,255,.16) !important; }}
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {{ color: rgba(255,255,255,.6) !important; }}

.stTabs [data-baseweb="tab-list"] {{
    gap: 4px; background: #E9EEF2; padding: 4px; border-radius: 12px; width: fit-content; max-width: 100%;
    flex-wrap: wrap;
}}
.stTabs [data-baseweb="tab"] {{
    height: 36px; padding: 0 14px; background: transparent; border-radius: 9px;
    font-size: .84rem; font-weight: 650;
}}
.stTabs [aria-selected="true"] {{ background: {SURFACE}; box-shadow: 0 1px 4px rgba(15,23,42,.10); }}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{ display: none; }}

div[data-testid="stDataFrame"] {{ border: 1px solid {BORDER}; border-radius: 12px; overflow: hidden; }}
div[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius: 14px !important; }}
div[data-testid="stExpander"] details {{ border-radius: 12px !important; border-color: {BORDER} !important; background: {SURFACE}; }}
div[data-testid="stFileUploaderDropzone"] {{
    border-radius: 14px; border: 2px dashed #B9C6D2; background: #FAFCFD;
}}
hr {{ border-color: {BORDER}; }}
</style>
"""


def inject_css() -> None:
    """Inject the stylesheet. Safe to call on every rerun."""
    st.markdown(_CSS, unsafe_allow_html=True)


def severity_color(severity: str) -> str:
    return SEVERITY_COLORS.get(severity, MUTED)


def verdict_color(verdict: str) -> str:
    return VERDICT_COLORS.get(verdict, MUTED)


def result_color(result: str) -> str:
    return RESULT_COLORS.get(result, MUTED)


def status_color(status: str) -> str:
    return STATUS_COLORS.get(status, MUTED)
