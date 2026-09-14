"""Visual language for the application.

The interface is meant to read as an enforcement tool rather than a generic
Streamlit prototype: a restrained institutional palette, dense information
cards, and status colour used consistently for severity and verdict everywhere.
"""

from __future__ import annotations

import streamlit as st

BRAND = "#0F3D3E"
BRAND_LIGHT = "#17595B"
ACCENT = "#C9A227"
INK = "#1B1B1F"
MUTED = "#5B6068"
SURFACE = "#FFFFFF"
CANVAS = "#F4F6F8"
BORDER = "#DDE2E8"

SEVERITY_COLORS = {
    "CRITICAL": "#B3261E",
    "HIGH": "#D9480F",
    "MEDIUM": "#B88400",
    "LOW": "#2F6F4E",
    "INFO": "#5B6068",
}

VERDICT_COLORS = {
    "COMPLIANT": "#2F6F4E",
    "NON_COMPLIANT": "#B3261E",
    "REVIEW_REQUIRED": "#B88400",
    "INCONCLUSIVE": "#5B6068",
}

RESULT_COLORS = {
    "PASS": "#2F6F4E",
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
    "#0F3D3E", "#C9A227", "#2F6F4E", "#B3261E",
    "#1D4ED8", "#D9480F", "#6D6875", "#0891B2",
]


_CSS = f"""
<style>
:root {{
    --mg-brand: {BRAND};
    --mg-accent: {ACCENT};
    --mg-ink: {INK};
    --mg-muted: {MUTED};
    --mg-border: {BORDER};
    --mg-canvas: {CANVAS};
}}

.stApp {{ background: {CANVAS}; }}

/* Tighten Streamlit's default vertical rhythm - this is a dense tool. */
.block-container {{ padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1420px; }}

h1, h2, h3, h4 {{ color: {INK}; letter-spacing: -0.012em; }}
h1 {{ font-size: 1.72rem !important; font-weight: 700 !important; }}
h2 {{ font-size: 1.24rem !important; font-weight: 650 !important; }}
h3 {{ font-size: 1.03rem !important; font-weight: 650 !important; }}

/* ---------- Masthead ---------- */
.mg-masthead {{
    background: linear-gradient(122deg, {BRAND} 0%, {BRAND_LIGHT} 68%, #1E6F62 100%);
    color: #fff; border-radius: 14px; padding: 20px 26px; margin-bottom: 18px;
    box-shadow: 0 10px 26px rgba(15,61,62,.20);
}}
.mg-masthead h1 {{ color: #fff !important; margin: 0 0 3px 0; font-size: 1.58rem !important; }}
.mg-masthead p {{ margin: 0; color: rgba(255,255,255,.86); font-size: .9rem; }}
.mg-masthead .mg-meta {{
    margin-top: 12px; display: flex; gap: 8px; flex-wrap: wrap;
}}
.mg-masthead .mg-meta span {{
    background: rgba(255,255,255,.15); border: 1px solid rgba(255,255,255,.22);
    border-radius: 999px; padding: 3px 11px; font-size: .74rem; font-weight: 600;
    letter-spacing: .02em;
}}

/* ---------- Cards ---------- */
.mg-card {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px;
    padding: 16px 18px; height: 100%;
}}
.mg-card--accent {{ border-left: 4px solid {ACCENT}; }}

.mg-metric {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px;
    padding: 14px 16px; height: 100%;
    border-top: 3px solid var(--mg-metric-color, {BRAND});
}}
.mg-metric .mg-metric-value {{
    font-size: 1.85rem; font-weight: 700; line-height: 1.1; color: {INK};
    font-variant-numeric: tabular-nums;
}}
.mg-metric .mg-metric-label {{
    font-size: .71rem; font-weight: 650; text-transform: uppercase;
    letter-spacing: .07em; color: {MUTED}; margin-top: 3px;
}}
.mg-metric .mg-metric-help {{ font-size: .74rem; color: {MUTED}; margin-top: 6px; }}

/* ---------- Badges ---------- */
.mg-badge {{
    display: inline-block; padding: 2px 9px; border-radius: 999px;
    font-size: .7rem; font-weight: 700; letter-spacing: .045em;
    text-transform: uppercase; color: #fff; white-space: nowrap;
}}
.mg-badge--outline {{
    background: transparent !important; border: 1px solid currentColor;
}}
.mg-chip {{
    display: inline-block; padding: 2px 9px; border-radius: 6px; font-size: .74rem;
    font-weight: 600; background: #EEF1F4; color: {INK}; border: 1px solid {BORDER};
    margin-right: 5px;
}}

/* ---------- Verdict banner ---------- */
.mg-verdict {{
    border-radius: 12px; padding: 18px 22px; color: #fff; margin-bottom: 4px;
    display: flex; align-items: center; justify-content: space-between; gap: 16px;
}}
.mg-verdict .mg-verdict-label {{
    font-size: 1.5rem; font-weight: 750; letter-spacing: .01em; line-height: 1.1;
}}
.mg-verdict .mg-verdict-sub {{ font-size: .82rem; opacity: .9; margin-top: 3px; }}
.mg-verdict .mg-verdict-score {{
    font-size: 2.4rem; font-weight: 750; line-height: 1;
    font-variant-numeric: tabular-nums;
}}
.mg-verdict .mg-verdict-score small {{ font-size: .8rem; font-weight: 600; opacity: .85; }}

/* ---------- Declaration checklist ---------- */
.mg-decl {{
    display: flex; align-items: flex-start; gap: 10px; padding: 9px 12px;
    border: 1px solid {BORDER}; border-radius: 9px; background: {SURFACE};
    margin-bottom: 6px;
}}
.mg-decl .mg-decl-icon {{
    font-weight: 800; font-size: .95rem; width: 18px; text-align: center; flex: none;
    line-height: 1.35;
}}
.mg-decl .mg-decl-name {{ font-weight: 650; font-size: .84rem; color: {INK}; }}
.mg-decl .mg-decl-value {{ font-size: .8rem; color: {MUTED}; word-break: break-word; }}

/* ---------- Evidence chain ---------- */
.mg-chain {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 6px 0 12px 0; }}
.mg-chain .mg-chain-step {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 5px 11px; font-size: .73rem; font-weight: 650; color: {INK};
}}
.mg-chain .mg-chain-step.is-active {{
    background: {BRAND}; border-color: {BRAND}; color: #fff;
}}
.mg-chain .mg-chain-arrow {{ color: {MUTED}; font-size: .8rem; }}

/* ---------- Misc ---------- */
.mg-note {{
    background: #FFF8E6; border: 1px solid #F0DFA8; border-left: 4px solid {ACCENT};
    border-radius: 9px; padding: 11px 14px; font-size: .82rem; color: #5A4A12;
}}
.mg-legal {{
    background: #F7F8FA; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 11px 14px; font-size: .76rem; color: {MUTED}; line-height: 1.5;
}}
.mg-rule-ref {{
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: .74rem; color: {BRAND}; font-weight: 650;
}}

/* Streamlit widget polish */
div[data-testid="stMetricValue"] {{ font-size: 1.6rem; }}
section[data-testid="stSidebar"] {{ background: {SURFACE}; border-right: 1px solid {BORDER}; }}
section[data-testid="stSidebar"] .block-container {{ padding-top: 1.1rem; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 3px; }}
.stTabs [data-baseweb="tab"] {{
    height: 40px; padding: 0 15px; background: transparent;
    font-size: .87rem; font-weight: 600;
}}
.stTabs [aria-selected="true"] {{ background: {SURFACE}; border-radius: 8px 8px 0 0; }}
div[data-testid="stDataFrame"] {{ border: 1px solid {BORDER}; border-radius: 9px; }}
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
