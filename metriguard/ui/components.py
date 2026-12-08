"""Reusable presentation components."""

from __future__ import annotations

import html

import streamlit as st

from ..core.config import APP_NAME, APP_TAGLINE
from ..core.enums import CheckResult, ComplianceVerdict, Severity
from .theme import (
    BRAND, MUTED, result_color, severity_color, status_color, verdict_color,
)


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


def masthead(title: str, subtitle: str = "", chips: list[str] | None = None) -> None:
    """Page masthead with optional context chips."""
    chip_html = ""
    if chips:
        chip_html = (
            '<div class="mg-meta">'
            + "".join(f"<span>{_esc(c)}</span>" for c in chips)
            + "</div>"
        )
    st.markdown(
        f'<div class="mg-masthead"><h1>{_esc(title)}</h1>'
        f"<p>{_esc(subtitle or APP_TAGLINE)}</p>{chip_html}</div>",
        unsafe_allow_html=True,
    )


def metric_card(
    label: str, value, help_text: str = "", color: str = BRAND, icon: str = ""
) -> None:
    """A single KPI tile."""
    help_html = (
        f'<div class="mg-metric-help">{_esc(help_text)}</div>' if help_text else ""
    )
    icon_html = f'<div class="mg-metric-icon">{_esc(icon)}</div>' if icon else ""
    # Built on one line: an empty interpolation on its own line would end the
    # HTML block and Markdown would render the indented remainder as code.
    st.markdown(
        f'<div class="mg-metric" style="--mg-metric-color:{color}">{icon_html}'
        f'<div class="mg-metric-value" style="color:{color}">{_esc(value)}</div>'
        f'<div class="mg-metric-label">{_esc(label)}</div>{help_html}</div>',
        unsafe_allow_html=True,
    )


def metric_row(items: list[tuple]) -> None:
    """Render KPI tiles as (label, value, help, color[, icon]) across equal columns."""
    if not items:
        return
    for col, item in zip(st.columns(len(items)), items):
        label, value, help_text, color = item[:4]
        icon = item[4] if len(item) > 4 else ""
        with col:
            metric_card(label, value, help_text, color, icon)


def badge(text: str, color: str, outline: bool = False) -> str:
    """Return badge HTML (caller embeds it)."""
    cls = "mg-badge mg-badge--outline" if outline else "mg-badge"
    style = f"color:{color}" if outline else f"background:{color}"
    return f'<span class="{cls}" style="{style}">{_esc(text)}</span>'


def severity_badge(severity: str) -> str:
    return badge(severity, severity_color(severity))


def verdict_badge(verdict: str) -> str:
    label = verdict.replace("_", " ").title()
    return badge(label, verdict_color(verdict))


def result_badge(result: str) -> str:
    label = result.replace("_", " ").title()
    return badge(label, result_color(result))


def status_badge(status: str) -> str:
    label = status.replace("_", " ").title()
    return badge(label, status_color(status))


def verdict_banner(
    verdict: ComplianceVerdict | str, score: float, subtitle: str = ""
) -> None:
    """The headline verdict + compliance indicator."""
    value = verdict.value if isinstance(verdict, ComplianceVerdict) else verdict
    label = value.replace("_", " ").title()
    colour = verdict_color(value)
    icon = {
        "COMPLIANT": "✓", "NON_COMPLIANT": "✕", "REVIEW_REQUIRED": "⚑",
        "INCONCLUSIVE": "?",
    }.get(value, "•")
    st.markdown(
        f"""<div class="mg-verdict"
                 style="background:linear-gradient(120deg,{colour} 0%,{colour}E6 60%,{colour}CC 100%)">
            <div style="display:flex;align-items:center;gap:18px;position:relative;z-index:1">
                <div style="width:52px;height:52px;border-radius:14px;background:rgba(255,255,255,.16);
                            display:grid;place-items:center;font-size:1.6rem;font-weight:800">{icon}</div>
                <div>
                    <div class="mg-verdict-kicker">Screening verdict</div>
                    <div class="mg-verdict-label">{_esc(label)}</div>
                    <div class="mg-verdict-sub">{_esc(subtitle)}</div>
                </div>
            </div>
            <div class="mg-ring" style="--p:{max(0.0, min(100.0, score)):.0f}">
                <span>{score:.0f}<small>OF 100</small></span>
            </div>
        </div>""",
        unsafe_allow_html=True,
    )
    st.caption(
        "The compliance indicator is a transparent triage aid, not a legal "
        "conclusion. Every finding remains subject to the inspector's decision."
    )


def declaration_row(
    name: str, value: str, result: CheckResult | str, detail: str = ""
) -> None:
    """One line of the declaration checklist."""
    code = result.value if isinstance(result, CheckResult) else str(result)
    icon = {
        "PASS": "✓", "FAIL": "✕", "WARNING": "⚠",
        "REQUIRES_HUMAN_REVIEW": "?", "NOT_APPLICABLE": "–",
    }.get(code, "•")
    colour = result_color(code)
    detail_html = (
        f'<div class="mg-decl-value" style="color:{MUTED};font-style:italic">{_esc(detail)}</div>'
        if detail else ""
    )
    st.markdown(
        f"""<div class="mg-decl">
            <div class="mg-decl-icon" style="color:{colour}">{icon}</div>
            <div style="flex:1;min-width:0">
                <div class="mg-decl-name">{_esc(name)}</div>
                <div class="mg-decl-value">{_esc(value) or "<em>Not detected</em>"}</div>{detail_html}
            </div>
        </div>""",
        unsafe_allow_html=True,
    )


#: The canonical evidence chain, rendered on every finding.
CHAIN_STEPS = (
    "Image", "OCR", "Extracted field", "Applicable rule",
    "Validation", "Finding", "Inspector decision", "Report",
)


def evidence_chain(active: str = "") -> None:
    """Render the compliance evidence chain, optionally highlighting a step."""
    parts = []
    for i, step in enumerate(CHAIN_STEPS):
        cls = "mg-chain-step is-active" if step == active else "mg-chain-step"
        parts.append(f'<span class="{cls}">{_esc(step)}</span>')
        if i < len(CHAIN_STEPS) - 1:
            parts.append('<span class="mg-chain-arrow">→</span>')
    st.markdown(f'<div class="mg-chain">{"".join(parts)}</div>', unsafe_allow_html=True)


def note(text: str) -> None:
    st.markdown(f'<div class="mg-note">{_esc(text)}</div>', unsafe_allow_html=True)


def legal_note(text: str) -> None:
    st.markdown(f'<div class="mg-legal">{_esc(text)}</div>', unsafe_allow_html=True)


def rule_reference(rule_id: str, legal_reference: str) -> None:
    st.markdown(
        f'<span class="mg-rule-ref">{_esc(rule_id)}</span> '
        f'<span style="color:{MUTED};font-size:.78rem">· {_esc(legal_reference)}</span>',
        unsafe_allow_html=True,
    )


def confidence_bar(confidence: float, label: str = "Confidence") -> None:
    """A labelled confidence meter."""
    pct = max(0.0, min(1.0, float(confidence)))
    colour = "#2F6F4E" if pct >= 0.8 else "#B88400" if pct >= 0.55 else "#B3261E"
    st.markdown(
        f"""<div style="font-size:.74rem;color:{MUTED};font-weight:600;
                    text-transform:uppercase;letter-spacing:.05em">{_esc(label)}</div>
        <div style="display:flex;align-items:center;gap:9px;margin-top:3px">
            <div style="flex:1;height:7px;background:#E8EBEF;border-radius:99px;overflow:hidden">
                <div style="width:{pct*100:.0f}%;height:100%;background:{colour}"></div>
            </div>
            <div style="font-size:.82rem;font-weight:700;color:{colour};
                        font-variant-numeric:tabular-nums">{pct:.0%}</div>
        </div>""",
        unsafe_allow_html=True,
    )


def demo_banner() -> None:
    st.markdown(
        """<div class="mg-note">
        <b>Synthetic demonstration data.</b> Records marked as demo data were produced
        from computer-generated label images for demonstration purposes. They are not
        real products and represent no real manufacturer.
        </div>""",
        unsafe_allow_html=True,
    )


def empty_state(title: str, body: str, icon: str = "📭") -> None:
    st.markdown(
        f"""<div class="mg-card" style="text-align:center;padding:34px 20px">
            <div style="font-size:2.1rem;line-height:1">{icon}</div>
            <div style="font-weight:700;margin-top:9px;font-size:1rem">{_esc(title)}</div>
            <div style="color:{MUTED};font-size:.86rem;margin-top:5px">{_esc(body)}</div>
        </div>""",
        unsafe_allow_html=True,
    )


def severity_legend() -> None:
    chips = "".join(
        f'<span class="mg-chip" style="border-color:{severity_color(s.value)};'
        f'color:{severity_color(s.value)};background:#fff">{s.value}</span>'
        for s in Severity
    )
    st.markdown(f"<div>{chips}</div>", unsafe_allow_html=True)


def app_footer() -> None:
    st.divider()
    st.caption(
        f"{APP_NAME} · Automated screening support for the Legal Metrology "
        "(Packaged Commodities) Rules, 2011. Findings are indicative and do not "
        "constitute a legal determination. The Gazette text of the Act and Rules prevails."
    )


# --------------------------------------------------------------------------- #
# Newer building blocks
# --------------------------------------------------------------------------- #
#: Stages of the live analysis pipeline, as shown in the stepper.
PIPELINE_STAGES = (
    ("01", "Perception", "Preprocess + OCR"),
    ("02", "Correction", "Domain lexicon repair"),
    ("03", "Interpretation", "Extract declarations"),
    ("04", "Applicability", "Which rules apply"),
    ("05", "Validation", "Deterministic checks"),
    ("06", "Evidence", "Score + reliability gate"),
)


def pipeline_stepper(active: int = -1, done_through: int = -1, detail: dict | None = None) -> str:
    """HTML for the pipeline stepper. ``active`` animates, ``done_through`` is ticked."""
    detail = detail or {}
    cells = []
    for i, (k, title, desc) in enumerate(PIPELINE_STAGES):
        cls = "mg-step"
        if i <= done_through:
            cls += " is-done"
        elif i == active:
            cls += " is-run"
        mark = "✓ " if i <= done_through else ""
        cells.append(
            f'<div class="{cls}"><div class="mg-step-k">{mark}Stage {k}</div>'
            f'<div class="mg-step-t">{_esc(title)}</div>'
            f'<div class="mg-step-d">{_esc(detail.get(i, desc))}</div></div>'
        )
    return f'<div class="mg-stepper" style="--n:{len(PIPELINE_STAGES)}">{"".join(cells)}</div>'


def insight(kicker: str, body_html: str) -> None:
    """A small highlighted insight card (body is trusted HTML built by the caller)."""
    st.markdown(
        f'<div class="mg-insight"><b class="k">{_esc(kicker)}</b>{body_html}</div>',
        unsafe_allow_html=True,
    )


def feature(icon: str, title: str, body: str, new: bool = False) -> None:
    tag = '<span class="mg-new">NEW</span>' if new else ""
    st.markdown(
        f"""<div class="mg-feature">
            <div class="mg-feature-icon">{_esc(icon)}</div>
            <div class="mg-feature-title">{_esc(title)}{tag}</div>
            <div class="mg-feature-body">{_esc(body)}</div>
        </div>""",
        unsafe_allow_html=True,
    )


def section_header(title: str, caption: str = "", kicker: str = "") -> None:
    kick = (
        f'<div style="font-size:.66rem;font-weight:800;letter-spacing:.14em;'
        f'text-transform:uppercase;color:{BRAND};margin-bottom:2px">{_esc(kicker)}</div>'
        if kicker else ""
    )
    cap = (
        f'<div style="font-size:.84rem;color:{MUTED};margin-top:2px">{_esc(caption)}</div>'
        if caption else ""
    )
    st.markdown(
        f'<div style="margin:6px 0 10px 0">{kick}'
        f'<div style="font-size:1.12rem;font-weight:800;color:#0F172A;letter-spacing:-.015em">'
        f"{_esc(title)}</div>{cap}</div>",
        unsafe_allow_html=True,
    )
