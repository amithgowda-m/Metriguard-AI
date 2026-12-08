"""Enforcement dashboard. Every number is read from the database."""

from __future__ import annotations

import streamlit as st

from metriguard.core.repository import (
    dashboard_summary, inspections_df, rule_pass_rates, violations_df,
)
from metriguard.ui import charts, components as c
from metriguard.ui.state import current_user
from metriguard.ui.theme import BRAND, severity_color, verdict_color

user = current_user()

c.masthead(
    f"Welcome, {user['full_name'].split()[0] if user else 'Inspector'}",
    "Compliance screening overview for packaged commodities under the "
    "Legal Metrology (Packaged Commodities) Rules, 2011.",
    chips=[
        user["designation"] or "Inspector" if user else "Inspector",
        f"Jurisdiction: {user['jurisdiction'] or 'National'}" if user else "",
    ],
)

include_demo = st.toggle(
    "Include synthetic demonstration data",
    value=True,
    help=(
        "Demonstration records are generated from synthetic label images and are "
        "clearly marked. Turn this off to see only inspections you have run."
    ),
)

summary = dashboard_summary(include_demo)
insp = inspections_df(include_demo)
viol = violations_df(include_demo)

if summary["total"] == 0:
    c.empty_state(
        "No inspections yet",
        "Open “New Inspection” to analyse a packaged commodity, or load one of the "
        "five built-in demonstration scenarios.",
        icon="🔍",
    )
    if st.button("Start a new inspection", type="primary"):
        st.switch_page("metriguard/app_pages/inspection.py")
    c.app_footer()
    st.stop()

# --------------------------------------------------------------------------- #
# KPI row
# --------------------------------------------------------------------------- #
c.metric_row([
    ("Total inspections", summary["total"],
     f"{summary['last_7_days']} in the last 7 days", BRAND, "🔍"),
    ("Compliant", summary["compliant"],
     f"{summary['compliant'] / summary['total']:.0%} of inspections",
     verdict_color("COMPLIANT"), "✅"),
    ("Non-compliant", summary["non_compliant"],
     f"{summary['non_compliant'] / summary['total']:.0%} of inspections",
     verdict_color("NON_COMPLIANT"), "⛔"),
    ("Pending review", summary["pending_review"],
     "Findings awaiting an inspector decision", verdict_color("REVIEW_REQUIRED"), "⚖️"),
    ("Critical / high", summary["high_severity"],
     "High-severity findings raised", severity_color("CRITICAL"), "🚨"),
])

st.write("")
c.metric_row([
    ("Mean compliance indicator", f"{summary['avg_score']:.0f}",
     "Across all inspections", BRAND, "📈"),
    ("Total findings", summary["total_violations"],
     f"{summary['confirmed']} confirmed by an inspector", severity_color("HIGH"), "🧾"),
    ("Products tracked", summary["products"],
     "Distinct products in the repository", "#1D4ED8", "📦"),
    ("Mean analysis time", f"{summary['avg_processing_ms'] / 1000:.1f}s",
     "OCR through to rule evaluation", "#0891B2", "⚡"),
])

if include_demo and bool(insp["is_demo"].any()):
    st.write("")
    c.demo_banner()

# --------------------------------------------------------------------------- #
# Live insights
# --------------------------------------------------------------------------- #
from html import escape as _e  # noqa: E402

from metriguard.compliance.risk import risk_table  # noqa: E402

st.write("")
ins = st.columns(3)
risk = risk_table(insp, viol)
with ins[0]:
    if not risk.empty:
        top = risk.iloc[0]
        c.insight(
            "Highest-risk entity",
            f"<b>{_e(top['entity'])}</b> · risk {top['risk_score']:.0f}/100 "
            f"({top['risk_band']})<br><span style='color:#5B6472'>{_e(top['why'])}</span>",
        )
    else:
        c.insight("Highest-risk entity", "No history yet.")
    if st.button("Open Risk Radar →", use_container_width=True, key="dash_risk"):
        st.switch_page("metriguard/app_pages/risk.py")
with ins[1]:
    if not viol.empty:
        top_rule = viol["rule_id"].value_counts()
        rid = top_rule.index[0]
        title = viol.loc[viol["rule_id"] == rid, "rule_title"].iloc[0]
        c.insight(
            "Most-breached requirement",
            f"<b>{_e(rid)}</b> · {_e(title)}<br><span style='color:#5B6472'>"
            f"{int(top_rule.iloc[0])} finding(s), {top_rule.iloc[0] / len(viol):.0%} of all</span>",
        )
    else:
        c.insight("Most-breached requirement", "No findings recorded.")
    if st.button("Open violations →", use_container_width=True, key="dash_viol"):
        st.switch_page("metriguard/app_pages/violations.py")
with ins[2]:
    from metriguard.dataset.benchmark import results_frame, summarise  # noqa: E402

    bench = {k: summarise(results_frame(k)) for k in ("rapidocr", "custom")}
    bench = {k: v for k, v in bench.items() if v}
    if bench:
        k, s = next(iter(bench.items()))
        c.insight(
            "Field benchmark",
            f"<b>{s['readable_pct']:.0f}%</b> of {s['processed']} real photos readable "
            f"({'RapidOCR' if k == 'rapidocr' else 'Custom MLP'})<br>"
            f"<span style='color:#5B6472'>Reliability gate engaged on {s['gate_pct']:.0f}%: "
            "no false accusations from unreadable photos</span>",
        )
    else:
        c.insight("Field benchmark", "Run the benchmark on real Indian products.")
    if st.button("Open Field Benchmark →", use_container_width=True, key="dash_bench"):
        st.switch_page("metriguard/app_pages/benchmark.py")

st.divider()

# --------------------------------------------------------------------------- #
# Charts
# --------------------------------------------------------------------------- #
left, right = st.columns([1.45, 1], gap="large")
with left:
    st.plotly_chart(charts.inspection_trend(insp), use_container_width=True)
with right:
    st.plotly_chart(charts.compliance_distribution(insp), use_container_width=True)

left, right = st.columns(2, gap="large")
with left:
    st.plotly_chart(charts.severity_distribution(viol), use_container_width=True)
with right:
    st.plotly_chart(charts.violations_by_category(viol), use_container_width=True)

left, right = st.columns(2, gap="large")
with left:
    st.plotly_chart(charts.violations_by_rule(viol), use_container_width=True)
with right:
    st.plotly_chart(charts.product_categories(insp), use_container_width=True)

st.divider()

# --------------------------------------------------------------------------- #
# Attention queue + recent activity
# --------------------------------------------------------------------------- #
left, right = st.columns([1, 1], gap="large")

with left:
    st.subheader("Requires attention")
    st.caption("Highest-severity findings that no inspector has yet decided on.")

    if viol.empty:
        c.empty_state("Nothing outstanding", "No findings are awaiting review.", icon="✅")
    else:
        pending = viol[viol["status"].isin(["AI_FLAGGED", "UNDER_REVIEW"])]
        order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
        pending = pending.assign(rank=pending["severity"].map(order)).sort_values(
            ["rank", "created_at"], ascending=[True, False]
        )

        if pending.empty:
            c.empty_state(
                "Review queue clear", "Every finding has an inspector decision.", icon="✅"
            )
        else:
            for _, row in pending.head(6).iterrows():
                st.markdown(
                    f"""<div class="mg-card" style="margin-bottom:7px;padding:12px 15px">
                        <div style="display:flex;justify-content:space-between;gap:10px">
                            <div style="font-weight:650;font-size:.88rem">{row['rule_title']}</div>
                            {c.severity_badge(row['severity'])}
                        </div>
                        <div style="font-size:.78rem;color:#5B6068;margin-top:4px">
                            {row['product']} · {row['inspection_ref']}
                        </div>
                        <div style="font-size:.76rem;color:#5B6068;margin-top:3px">
                            <span class="mg-rule-ref">{row['rule_id']}</span> · {row['legal_reference']}
                        </div>
                    </div>""",
                    unsafe_allow_html=True,
                )
            if st.button("Open the violations queue", use_container_width=True):
                st.switch_page("metriguard/app_pages/violations.py")

with right:
    st.subheader("Recent inspections")
    st.caption("Most recently analysed packages.")

    recent = insp.head(8)[
        ["reference", "product", "verdict", "compliance_score", "inspector", "created_at"]
    ].copy()
    recent["created_at"] = recent["created_at"].dt.strftime("%d %b %Y %H:%M")
    recent.columns = ["Reference", "Product", "Verdict", "Score", "Inspector", "Analysed"]

    st.dataframe(
        recent,
        hide_index=True,
        use_container_width=True,
        column_config={
            "Score": st.column_config.ProgressColumn(
                "Score", min_value=0, max_value=100, format="%.0f"
            ),
            "Verdict": st.column_config.TextColumn("Verdict"),
        },
    )
    if st.button("Open inspection history", use_container_width=True):
        st.switch_page("metriguard/app_pages/history.py")

st.divider()

# --------------------------------------------------------------------------- #
# Rule performance
# --------------------------------------------------------------------------- #
st.subheader("Rule performance")
st.caption(
    "Pass rate per rule across every inspection. Low pass rates indicate "
    "requirements the market is most frequently failing."
)

rates = rule_pass_rates()
if rates.empty:
    c.empty_state("No checks recorded", "Run an inspection to populate this table.")
else:
    display = rates[[
        "rule_id", "title", "category", "PASS", "FAIL",
        "REQUIRES_HUMAN_REVIEW", "NOT_APPLICABLE", "pass_rate",
    ]].copy()
    display.columns = [
        "Rule", "Requirement", "Category", "Passed", "Failed",
        "Review", "N/A", "Pass rate",
    ]
    st.dataframe(
        display,
        hide_index=True,
        use_container_width=True,
        column_config={
            "Pass rate": st.column_config.ProgressColumn(
                "Pass rate", min_value=0, max_value=100, format="%.0f%%"
            ),
        },
    )

c.app_footer()
