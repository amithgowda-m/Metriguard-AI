"""The versioned legal rule repository, rendered from the JSON source of truth."""

from __future__ import annotations

import json

import streamlit as st

from metriguard.core.repository import rule_pass_rates
from metriguard.ui import components as c
from metriguard.ui.state import cached_ruleset
from metriguard.ui.theme import BRAND, MUTED, severity_color
from metriguard.vision.font_analysis import RULE7_TABLE_I

ruleset = cached_ruleset()
rules = ruleset.get("rules", [])

c.masthead(
    "Legal Rule Repository",
    f"{ruleset.get('title', '')} — {len(rules)} machine-evaluated rules, "
    f"version {ruleset.get('version', '')}.",
    chips=[
        ruleset.get("notification", ""),
        f"Amended up to {ruleset.get('amended_upto', '')}",
    ],
)

st.markdown(
    f'<div class="mg-legal">{ruleset.get("disclaimer", "")}</div>',
    unsafe_allow_html=True,
)

tab_rules, tab_table, tab_sources, tab_raw = st.tabs(
    ["📜 Rules", "📏 Rule 7 font table", "🔗 Sources", "🧾 Raw ruleset"]
)

# --------------------------------------------------------------------------- #
# Rules
# --------------------------------------------------------------------------- #
with tab_rules:
    rates = rule_pass_rates()
    rate_lookup = (
        dict(zip(rates["rule_id"], rates["pass_rate"])) if not rates.empty else {}
    )
    assessed_lookup = (
        dict(zip(rates["rule_id"], rates["assessed"])) if not rates.empty else {}
    )

    cols = st.columns([1.4, 1, 1])
    search = cols[0].text_input("Search rules", placeholder="MRP, quantity, importer…")
    categories = cols[1].multiselect(
        "Category", sorted({r.get("category", "") for r in rules if r.get("category")})
    )
    severities = cols[2].multiselect(
        "Severity", ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
    )

    shown = rules
    if search:
        needle = search.lower()
        shown = [
            r for r in shown
            if needle in json.dumps(r).lower()
        ]
    if categories:
        shown = [r for r in shown if r.get("category") in categories]
    if severities:
        shown = [r for r in shown if r.get("severity") in severities]

    st.caption(f"Showing {len(shown)} of {len(rules)} rules.")

    for rule in shown:
        rule_id = rule["rule_id"]
        with st.container(border=True):
            head, meta = st.columns([3, 1.15])
            with head:
                st.markdown(f"**{rule_id} · {rule.get('title', '')}**")
                c.rule_reference(rule_id, rule.get("legal_reference", ""))
            with meta:
                pass_rate = rate_lookup.get(rule_id)
                assessed = assessed_lookup.get(rule_id, 0)
                rate_html = (
                    f"<div style='font-size:.74rem;color:{MUTED};margin-top:4px;"
                    f"text-align:right'>Pass rate {pass_rate:.0f}% "
                    f"({int(assessed)} assessed)</div>"
                    if pass_rate is not None else ""
                )
                st.markdown(
                    f"<div style='text-align:right'>"
                    f"{c.severity_badge(rule.get('severity', 'MEDIUM'))}</div>"
                    + rate_html,
                    unsafe_allow_html=True,
                )

            st.markdown(
                f"<div style='font-size:.84rem;margin-top:5px'>"
                f"<b>Requirement.</b> {rule.get('requirement', '')}</div>",
                unsafe_allow_html=True,
            )

            with st.expander("Applicability, validation and provenance"):
                st.markdown(f"**Applicability**\n\n{rule.get('applicability', '—')}")
                spec = rule.get("applicability_spec", {})
                st.markdown(
                    f"**Machine applicability**: `{spec.get('mode', 'MANDATORY')}`"
                    + (f" on condition `{spec['condition']}`" if spec.get("condition") else "")
                )
                st.markdown(f"**Validator**: `{rule.get('validator', '—')}`")
                fields = rule.get("fields", [])
                if fields:
                    st.markdown(
                        "**Declarations assessed**: "
                        + ", ".join(f.replace("_", " ").title() for f in fields)
                    )
                st.markdown(
                    f"**Recommended action**\n\n{rule.get('recommended_action', '—')}"
                )
                st.caption(
                    f"Category: {rule.get('category', '—')} · "
                    f"Version: {rule.get('version', '—')} · "
                    f"Source: {rule.get('source', '—')}"
                )
                if rule.get("tables"):
                    st.markdown("**Embedded table**")
                    st.json(rule["tables"])

# --------------------------------------------------------------------------- #
# Rule 7 table
# --------------------------------------------------------------------------- #
with tab_table:
    st.markdown("#### Rule 7(2) read with Table-I — minimum height of numerals and letters")
    st.caption(
        "Reproduced from the Legal Metrology (Packaged Commodities) Rules, 2011. "
        "The applicable band depends on the area of the principal display panel, "
        "computed under Rule 7(4)."
    )
    st.dataframe(
        [
            {
                "Principal display panel area": label,
                "Minimum height (mm)": f"{normal:.1f}",
                "If blown / formed / moulded (mm)": f"{moulded:.1f}",
            }
            for _, normal, moulded, label in RULE7_TABLE_I
        ],
        hide_index=True, use_container_width=True,
    )

    st.markdown("#### Rule 7(3) — width")
    st.info(
        "The width of the letter or numeral shall not be less than one third of its "
        "height, except in the case of the numeral “1” and the letters (i), (I) and (l).",
        icon="📏",
    )

    st.markdown("#### Rule 7(4) — how the panel area is computed")
    st.markdown(
        """
| Package shape | Principal display panel area |
| --- | --- |
| Rectangular, where one side is the display panel | height × width of that side |
| Cylindrical or nearly cylindrical | 40% of (height × circumference) |
| Any other shape | 40% of total surface area |

The area excludes the top, bottom, flanges of cans, and the shoulders and neck of
bottles and jars.
        """
    )

    c.note(
        "MetriGuard reports character height in pixels and converts to millimetres "
        "only when an inspector supplies a physical calibration. Without one, the "
        "font-size check returns “field verification required” rather than asserting "
        "a violation — a photograph carries no physical scale."
    )

# --------------------------------------------------------------------------- #
# Sources
# --------------------------------------------------------------------------- #
with tab_sources:
    st.markdown("#### Authoritative sources")
    st.caption(
        "Rules implemented in this system are transcribed from the sources below. "
        "No legal requirement in this repository was invented."
    )
    for source in ruleset.get("source_documents", []):
        with st.container(border=True):
            st.markdown(f"**{source.get('label', '')}**")
            st.caption(source.get("publisher", ""))
            if source.get("url"):
                st.markdown(f"[{source['url']}]({source['url']})")
            if source.get("local_copy"):
                st.caption(f"Local copy retained at `{source['local_copy']}`")

    st.markdown("#### Statutory framework")
    st.markdown(
        f"""
- **Parent statute:** {ruleset.get('statute', '')}
- **Notification:** {ruleset.get('notification', '')}
- **Amended up to:** {ruleset.get('amended_upto', '')}
- **Ruleset identifier:** `{ruleset.get('version', '')}`
        """
    )

# --------------------------------------------------------------------------- #
# Raw
# --------------------------------------------------------------------------- #
with tab_raw:
    st.caption(
        "The rule engine loads this file directly. Legal requirements live here and "
        "nowhere else in the codebase — no rule is hard-coded into the interface."
    )
    st.json(ruleset, expanded=False)
    st.download_button(
        "⬇️ Download the ruleset (JSON)",
        data=json.dumps(ruleset, indent=2, ensure_ascii=False),
        file_name=f"metriguard_ruleset_{ruleset.get('version', 'current')}.json",
        mime="application/json",
    )

c.app_footer()
