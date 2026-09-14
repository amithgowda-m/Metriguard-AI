"""Product repository and per-product compliance history over time."""

from __future__ import annotations

import streamlit as st

from metriguard.core.repository import (
    product_history, product_violation_history, products_df,
)
from metriguard.ui import charts, components as c
from metriguard.ui.theme import BRAND, MUTED, verdict_color

c.masthead(
    "Products",
    "Repository of scanned products, their inspection history and how their "
    "compliance has changed over time.",
    chips=["Repeat-inspection tracking", "Compliance trend per product"],
)

df = products_df()

if df.empty:
    c.empty_state(
        "No products recorded",
        "Products are created automatically when an inspection identifies one.",
        icon="📦",
    )
    c.app_footer()
    st.stop()

# --------------------------------------------------------------------------- #
# Filters + overview
# --------------------------------------------------------------------------- #
with st.container(border=True):
    cols = st.columns([1.5, 1, 1, 1])
    search = cols[0].text_input("Search", placeholder="Brand, commodity, manufacturer…")
    categories = cols[1].multiselect(
        "Category", sorted(df["category"].unique()),
        format_func=lambda v: v.replace("_", " ").title(),
    )
    imported_only = cols[2].checkbox("Imported only")
    repeat_only = cols[3].checkbox("Inspected more than once")

filtered = df.copy()
if search:
    needle = search.lower()
    mask = (
        filtered["product"].str.lower().str.contains(needle, na=False)
        | filtered["manufacturer"].fillna("").str.lower().str.contains(needle, na=False)
    )
    filtered = filtered[mask]
if categories:
    filtered = filtered[filtered["category"].isin(categories)]
if imported_only:
    filtered = filtered[filtered["is_imported"]]
if repeat_only:
    filtered = filtered[filtered["inspections"] > 1]

c.metric_row([
    ("Products tracked", len(df), "Distinct product identities", BRAND),
    ("Imported", int(df["is_imported"].sum()),
     "Subject to Rule 6(1)(aa)", "#1D4ED8"),
    ("Repeat-inspected", int((df["inspections"] > 1).sum()),
     "Seen on more than one occasion", "#0891B2"),
    ("Mean compliance", f"{df['avg_score'].mean():.0f}",
     "Across all products", verdict_color("COMPLIANT")),
])

st.divider()

if filtered.empty:
    c.empty_state("Nothing matches", "Adjust the filters above.", icon="🔍")
    c.app_footer()
    st.stop()

table = filtered[[
    "product", "manufacturer", "category", "net_quantity", "last_mrp",
    "country_of_origin", "inspections", "avg_score", "last_inspected",
]].copy()
table["category"] = table["category"].str.replace("_", " ").str.title()
table["last_inspected"] = table["last_inspected"].dt.strftime("%d %b %Y")
table["last_mrp"] = table["last_mrp"].map(
    lambda v: f"₹{v:,.2f}" if v and v == v else "—"
)
table.columns = [
    "Product", "Manufacturer", "Category", "Net quantity", "Last MRP",
    "Country of origin", "Inspections", "Mean score", "Last inspected",
]

st.dataframe(
    table, hide_index=True, use_container_width=True, height=300,
    column_config={
        "Mean score": st.column_config.ProgressColumn(
            "Mean score", min_value=0, max_value=100, format="%.0f"
        ),
    },
)

st.divider()

# --------------------------------------------------------------------------- #
# Product profile
# --------------------------------------------------------------------------- #
st.subheader("Product profile")

labels = {
    int(r["id"]): f"{r['product']} — {r['manufacturer'] or 'Unknown manufacturer'}"
    for _, r in filtered.iterrows()
}
product_id = st.selectbox(
    "Product", list(labels.keys()), format_func=lambda i: labels.get(int(i), str(i))
)
row = filtered[filtered["id"] == product_id].iloc[0]

profile_col, chart_col = st.columns([1, 1.4], gap="large")

with profile_col:
    st.markdown(
        f"""<div class="mg-card mg-card--accent">
        <div style="font-size:1.1rem;font-weight:750;color:{BRAND}">{row['product']}</div>
        <div style="font-size:.82rem;color:{MUTED};margin-top:3px">
            {row['manufacturer'] or 'Manufacturer not identified'}</div>
        <div style="margin-top:11px;font-size:.83rem;line-height:1.9">
            <b>Category:</b> {row['category'].replace('_', ' ').title()}<br>
            <b>Net quantity:</b> {row['net_quantity'] or '—'}<br>
            <b>Last declared MRP:</b>
                {f"₹{row['last_mrp']:,.2f}" if row['last_mrp'] == row['last_mrp'] and row['last_mrp'] else '—'}<br>
            <b>Country of origin:</b> {row['country_of_origin'] or '—'}<br>
            <b>Imported:</b> {'Yes' if row['is_imported'] else 'No'}<br>
            <b>Inspections:</b> {int(row['inspections'])}<br>
            <b>Mean compliance indicator:</b> {row['avg_score']:.0f}/100
        </div></div>""",
        unsafe_allow_html=True,
    )

history = product_history(int(product_id))

with chart_col:
    st.plotly_chart(
        charts.score_over_time(history, "Compliance indicator across inspections"),
        use_container_width=True,
    )

st.markdown("##### Inspection history")
if history.empty:
    st.info("No inspections recorded for this product.", icon="ℹ️")
else:
    display = history[[
        "reference", "created_at", "verdict", "compliance_score",
        "completeness_score", "readability_score", "inspector", "location",
    ]].copy()
    display["created_at"] = display["created_at"].dt.strftime("%d %b %Y %H:%M")
    display["verdict"] = display["verdict"].str.replace("_", " ").str.title()
    display.columns = [
        "Reference", "Analysed", "Verdict", "Score", "Completeness",
        "Readability", "Inspector", "Location",
    ]
    st.dataframe(
        display, hide_index=True, use_container_width=True,
        column_config={
            "Score": st.column_config.ProgressColumn(
                "Score", min_value=0, max_value=100, format="%.0f"
            ),
        },
    )

    first, last = history.iloc[0], history.iloc[-1]
    if len(history) > 1:
        delta = last["compliance_score"] - first["compliance_score"]
        direction = "improved" if delta > 1 else "declined" if delta < -1 else "held steady"
        st.caption(
            f"Between {first['created_at']:%d %b %Y} and {last['created_at']:%d %b %Y} "
            f"the compliance indicator {direction} by {abs(delta):.0f} points "
            f"({first['compliance_score']:.0f} → {last['compliance_score']:.0f})."
        )

st.markdown("##### Previous findings")
violations = product_violation_history(int(product_id))
if violations.empty:
    st.success("No findings have ever been raised against this product.", icon="✅")
else:
    recurring = violations["rule_id"].value_counts()
    repeated = recurring[recurring > 1]
    if not repeated.empty:
        st.warning(
            "Recurring findings across inspections: "
            + ", ".join(
                f"{rule} ({count}×)" for rule, count in repeated.items()
            )
            + ". Repeat findings against the same product may warrant escalation.",
            icon="🔁",
        )

    display = violations[[
        "created_at", "inspection_ref", "rule_id", "rule_title", "severity", "status",
    ]].copy()
    display["created_at"] = display["created_at"].dt.strftime("%d %b %Y")
    display["status"] = display["status"].str.replace("_", " ").str.title()
    display.columns = ["Date", "Inspection", "Rule", "Requirement", "Severity", "Status"]
    st.dataframe(display, hide_index=True, use_container_width=True)

c.app_footer()
