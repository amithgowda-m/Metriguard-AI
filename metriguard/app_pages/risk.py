"""Risk Radar - where should inspectors go next?"""

from __future__ import annotations

from html import escape

import streamlit as st

from metriguard.compliance.risk import WEIGHTS, risk_table
from metriguard.core.repository import inspections_df, violations_df
from metriguard.ui import charts, components as c

BAND_COLOURS = {"High": "#B3261E", "Elevated": "#D9480F", "Moderate": "#B88400", "Low": "#1F7A4D"}

c.masthead(
    "Risk Radar",
    "Risk-based inspection targeting: manufacturers ranked by compliance gap, severity, "
    "repeat offences and recency, so limited field capacity goes where it matters most.",
    chips=["Explainable scoring", "Repeat-offence detection", "Targeting, not evidence"],
)

include_demo = st.toggle("Include synthetic demonstration data", value=True)
table = risk_table(inspections_df(include_demo), violations_df(include_demo))

if table.empty:
    c.empty_state(
        "No inspection history yet",
        "Risk scores are built from saved inspections. Run and save a few inspections first.",
        icon="📡",
    )
    c.app_footer()
    st.stop()

counts = table["risk_band"].value_counts()
c.metric_row([
    ("Entities tracked", len(table), "Manufacturers / brands", "#0E4749", "🏭"),
    ("High risk", int(counts.get("High", 0)), "Score ≥ 70", BAND_COLOURS["High"], "🔴"),
    ("Elevated", int(counts.get("Elevated", 0)), "Score 50–69", BAND_COLOURS["Elevated"], "🟠"),
    ("Repeat offenders", int((table["repeat_rules"] != "").sum()),
     "Same rule breached twice or more", "#1D4ED8", "🔁"),
])

st.write("")
left, right = st.columns([1.35, 1], gap="large")
with left:
    st.plotly_chart(charts.risk_scatter(table), use_container_width=True)
with right:
    c.section_header("Recommended next inspections", kicker="Priority queue")
    for rank, row in table.head(5).iterrows():
        colour = BAND_COLOURS[row["risk_band"]]
        st.markdown(
            f"""<div class="mg-card" style="margin-bottom:8px;padding:12px 15px;
                    border-left:4px solid {colour}">
                <div style="display:flex;justify-content:space-between;gap:10px;align-items:center">
                    <div style="font-weight:800;font-size:.9rem">#{rank + 1} · {escape(row['entity'])}</div>
                    <div style="font-weight:800;color:{colour};font-variant-numeric:tabular-nums">
                        {row['risk_score']:.0f}<span style="font-size:.7rem;color:#5B6472"> /100</span></div>
                </div>
                <div style="font-size:.76rem;color:#5B6472;margin-top:4px">
                    {row['inspections']} inspection(s) · {row['findings']} finding(s) ·
                    last seen {row['days_since']:.0f} day(s) ago</div>
                <div style="font-size:.76rem;margin-top:3px">{escape(row['why'])}</div>
            </div>""",
            unsafe_allow_html=True,
        )

st.divider()
c.section_header("Full risk register", "Sorted by risk score.", kicker="Register")
st.dataframe(
    table[[
        "entity", "risk_band", "risk_score", "inspections", "avg_score", "findings",
        "critical_high", "repeat_rules", "days_since", "why",
    ]].rename(columns={
        "entity": "Manufacturer / brand", "risk_band": "Band", "risk_score": "Risk",
        "inspections": "Inspections", "avg_score": "Mean indicator", "findings": "Findings",
        "critical_high": "Critical/High", "repeat_rules": "Repeat rules",
        "days_since": "Days since", "why": "Why",
    }),
    hide_index=True, use_container_width=True,
    column_config={
        "Risk": st.column_config.ProgressColumn("Risk", min_value=0, max_value=100, format="%.0f"),
        "Mean indicator": st.column_config.ProgressColumn(
            "Mean indicator", min_value=0, max_value=100, format="%.0f"
        ),
    },
)

with st.expander("How the risk score is computed"):
    st.markdown(
        "\n".join(
            f"- **{name.title()}**: weight {weight}" for name, weight in WEIGHTS.items()
        )
        + "\n\nCompliance gap = 100 − mean indicator. Severity = critical/high findings per "
        "inspection (capped at 1). Density = findings per inspection ÷ 5 (capped). "
        "Repeat = rules breached in two or more inspections (two or more saturates). "
        "Recency decays linearly over 90 days. Bands: High ≥ 70, Elevated ≥ 50, "
        "Moderate ≥ 30, otherwise Low."
    )
    c.legal_note(
        "The risk score is a targeting aid for planning inspections. It is not evidence of "
        "any contravention and must not be cited as such."
    )

c.app_footer()
