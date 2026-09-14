"""Enforcement analytics across the whole inspection repository."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from metriguard.core.repository import (
    inspections_df, rule_pass_rates, violations_df,
)
from metriguard.ui import charts, components as c
from metriguard.ui.theme import BRAND, MUTED, severity_color

c.masthead(
    "Analytics",
    "Trends across inspections, findings and requirement categories — all computed "
    "live from the inspection repository.",
    chips=["Database-driven", "No hard-coded figures"],
)

include_demo = st.toggle("Include synthetic demonstration data", value=True)

insp = inspections_df(include_demo)
viol = violations_df(include_demo)

if insp.empty:
    c.empty_state("No data to analyse", "Run an inspection first.", icon="📊")
    c.app_footer()
    st.stop()

tab_overview, tab_rules, tab_manufacturers, tab_quality = st.tabs(
    ["📈 Overview", "📜 Rule performance", "🏭 Manufacturers", "🔬 Detection quality"]
)

# --------------------------------------------------------------------------- #
with tab_overview:
    c.metric_row([
        ("Inspections", len(insp), "Total analysed", BRAND),
        ("Findings", len(viol), "Total raised", severity_color("HIGH")),
        ("Findings per inspection",
         f"{len(viol) / max(1, len(insp)):.1f}", "Mean", "#0891B2"),
        ("Mean indicator", f"{insp['compliance_score'].mean():.0f}",
         "Across inspections", BRAND),
        ("Non-compliance rate",
         f"{(insp['verdict'] == 'NON_COMPLIANT').mean():.0%}",
         "Share of inspections", "#B3261E"),
    ])

    st.write("")
    st.plotly_chart(charts.inspection_trend(insp), use_container_width=True)

    left, right = st.columns(2, gap="large")
    left.plotly_chart(charts.compliance_distribution(insp), use_container_width=True)
    right.plotly_chart(charts.severity_distribution(viol), use_container_width=True)

    left, right = st.columns(2, gap="large")
    left.plotly_chart(charts.violations_by_category(viol), use_container_width=True)
    right.plotly_chart(charts.product_categories(insp), use_container_width=True)

    st.markdown("##### Compliance indicator components")
    components = pd.DataFrame({
        "Component": [
            "Declaration completeness", "Content validation",
            "Readability indicator", "Cross-source consistency",
        ],
        "Mean score": [
            insp["completeness_score"].mean(), insp["content_score"].mean(),
            insp["readability_score"].mean(), insp["consistency_score"].mean(),
        ],
    })
    st.plotly_chart(
        charts.score_components(
            dict(zip(components["Component"], components["Mean score"]))
        ),
        use_container_width=True,
    )

# --------------------------------------------------------------------------- #
with tab_rules:
    st.markdown("#### Which requirements is the market failing?")
    st.caption(
        "Pass rate is computed over assessed checks only — rules the applicability "
        "engine excluded are not counted against a product."
    )

    rates = rule_pass_rates()
    if rates.empty:
        c.empty_state("No checks recorded", "Run an inspection first.")
    else:
        st.plotly_chart(charts.violations_by_rule(viol, top_n=12), use_container_width=True)

        display = rates[[
            "rule_id", "title", "category", "PASS", "FAIL",
            "REQUIRES_HUMAN_REVIEW", "NOT_APPLICABLE", "assessed", "pass_rate",
        ]].copy()
        display.columns = [
            "Rule", "Requirement", "Category", "Passed", "Failed", "Review",
            "Not applicable", "Assessed", "Pass rate",
        ]
        st.dataframe(
            display, hide_index=True, use_container_width=True, height=430,
            column_config={
                "Pass rate": st.column_config.ProgressColumn(
                    "Pass rate", min_value=0, max_value=100, format="%.0f%%"
                ),
            },
        )

        worst = rates.head(3)
        if not worst.empty:
            st.markdown("##### Lowest-performing requirements")
            for _, row in worst.iterrows():
                st.markdown(
                    f"""<div class="mg-card" style="margin-bottom:7px;padding:12px 15px">
                    <div style="font-weight:650;font-size:.89rem">
                        {row['rule_id']} · {row['title']}</div>
                    <div style="font-size:.79rem;color:{MUTED};margin-top:3px">
                        Pass rate <b>{row['pass_rate']:.0f}%</b> over
                        {int(row['assessed'])} assessed checks ·
                        {int(row['FAIL'])} failed ·
                        {int(row['REQUIRES_HUMAN_REVIEW'])} referred for review</div>
                    </div>""",
                    unsafe_allow_html=True,
                )

# --------------------------------------------------------------------------- #
with tab_manufacturers:
    st.markdown("#### Compliance by manufacturer")
    st.caption(
        "Aggregated across every inspection. Manufacturers with repeat findings may "
        "warrant prioritised enforcement attention."
    )

    named = insp[insp["manufacturer"].fillna("").str.strip() != ""]
    if named.empty:
        c.empty_state(
            "No manufacturers identified",
            "Manufacturer names are extracted from the package where present.",
            icon="🏭",
        )
    else:
        grouped = (
            named.groupby("manufacturer")
            .agg(
                inspections=("id", "count"),
                mean_score=("compliance_score", "mean"),
                non_compliant=("verdict", lambda s: int((s == "NON_COMPLIANT").sum())),
            )
            .reset_index()
            .sort_values("mean_score")
        )

        if not viol.empty:
            finding_counts = (
                viol[viol["manufacturer"].fillna("").str.strip() != ""]
                .groupby("manufacturer").size().rename("findings")
            )
            grouped = grouped.merge(
                finding_counts, on="manufacturer", how="left"
            ).fillna({"findings": 0})
        else:
            grouped["findings"] = 0

        grouped["mean_score"] = grouped["mean_score"].round(1)
        grouped["findings"] = grouped["findings"].astype(int)
        display = grouped.rename(columns={
            "manufacturer": "Manufacturer", "inspections": "Inspections",
            "mean_score": "Mean indicator", "non_compliant": "Non-compliant",
            "findings": "Findings",
        })
        st.dataframe(
            display, hide_index=True, use_container_width=True,
            column_config={
                "Mean indicator": st.column_config.ProgressColumn(
                    "Mean indicator", min_value=0, max_value=100, format="%.0f"
                ),
            },
        )

# --------------------------------------------------------------------------- #
with tab_quality:
    st.markdown("#### Detection and processing quality")
    st.caption(
        "How reliably the perception layer is performing. Low readability scores "
        "usually indicate image capture problems rather than labelling defects."
    )

    c.metric_row([
        ("Mean readability", f"{insp['readability_score'].mean():.0f}",
         "Machine-generated indicator", BRAND),
        ("Mean analysis time", f"{insp['processing_ms'].mean() / 1000:.2f}s",
         "OCR through rule engine", "#0891B2"),
        ("Fastest", f"{insp['processing_ms'].min() / 1000:.2f}s", "", "#2F6F4E"),
        ("Slowest", f"{insp['processing_ms'].max() / 1000:.2f}s", "", "#B88400"),
    ])

    st.write("")
    left, right = st.columns(2, gap="large")

    with left:
        import plotly.express as px

        fig = px.histogram(
            insp, x="readability_score", nbins=18,
            title="Distribution of readability indicators",
            color_discrete_sequence=[BRAND],
        )
        fig.update_layout(
            height=330, margin=dict(l=10, r=10, t=40, b=10),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            xaxis_title="Readability indicator", yaxis_title="Inspections",
            showlegend=False,
        )
        st.plotly_chart(fig, use_container_width=True)

    with right:
        fig = px.scatter(
            insp, x="readability_score", y="compliance_score",
            color="verdict", size="processing_ms",
            title="Readability against compliance indicator",
            color_discrete_map={
                "COMPLIANT": "#2F6F4E", "NON_COMPLIANT": "#B3261E",
                "REVIEW_REQUIRED": "#B88400", "INCONCLUSIVE": "#5B6068",
            },
            hover_data=["reference", "product"],
        )
        fig.update_layout(
            height=330, margin=dict(l=10, r=10, t=40, b=10),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            xaxis_title="Readability indicator", yaxis_title="Compliance indicator",
            legend=dict(orientation="h", y=-0.25),
        )
        st.plotly_chart(fig, use_container_width=True)

    if not viol.empty:
        st.markdown("##### Finding status distribution")
        status = viol["status"].value_counts().reset_index()
        status.columns = ["Status", "Count"]
        status["Status"] = status["Status"].str.replace("_", " ").str.title()
        st.dataframe(status, hide_index=True, use_container_width=True)

        st.markdown("##### Automated confidence of findings")
        st.caption(
            "Findings carrying low automated confidence are, by design, routed to "
            "human review rather than asserted as violations."
        )
        st.dataframe(
            viol.groupby("severity")["confidence"]
            .agg(["count", "mean", "min", "max"])
            .round(2)
            .reset_index()
            .rename(columns={
                "severity": "Severity", "count": "Findings", "mean": "Mean confidence",
                "min": "Lowest", "max": "Highest",
            }),
            hide_index=True, use_container_width=True,
        )

c.app_footer()
