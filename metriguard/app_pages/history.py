"""Inspection history: search, filter and open a full inspection record."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from metriguard.compliance.engine import get_rule
from metriguard.core.enums import ComplianceVerdict, DeclarationField, ProductCategory
from metriguard.core.repository import (
    delete_inspection, inspection_checks, inspection_declarations,
    inspection_images, inspection_violations, inspections_df, image_ocr,
    load_inspection,
)
from metriguard.ui import components as c
from metriguard.ui.state import current_user, has_permission, set_active_inspection
from metriguard.ui.theme import BRAND, MUTED, result_color

user = current_user()

c.masthead(
    "Inspection History",
    "Search and retrieve previously scanned products, their findings and reports.",
    chips=["Full-text search", "Filterable repository"],
)

df = inspections_df(include_demo=True)

if df.empty:
    c.empty_state("No inspections yet", "Run an inspection to build the repository.", icon="📋")
    c.app_footer()
    st.stop()

# --------------------------------------------------------------------------- #
# Filters
# --------------------------------------------------------------------------- #
with st.container(border=True):
    row1 = st.columns([1.4, 1, 1, 1])
    search = row1[0].text_input(
        "Search", placeholder="Product, manufacturer, reference, location…"
    )
    verdicts = row1[1].multiselect(
        "Verdict", [v.value for v in ComplianceVerdict],
        format_func=lambda v: v.replace("_", " ").title(),
    )
    cats = row1[2].multiselect(
        "Product category", sorted(df["product_category"].unique()),
        format_func=lambda v: v.replace("_", " ").title(),
    )
    inspectors = row1[3].multiselect(
        "Inspector", sorted(df["inspector"].dropna().unique())
    )

    row2 = st.columns([1.2, 1, 1, 1])
    date_range = row2[0].date_input(
        "Date range",
        value=(date.today() - timedelta(days=90), date.today()),
        max_value=date.today(),
    )
    score_range = row2[1].slider("Compliance indicator", 0, 100, (0, 100))
    imported_only = row2[2].checkbox("Imported commodities only")
    hide_demo = row2[3].checkbox("Hide synthetic demo data")

filtered = df.copy()
if search:
    needle = search.lower()
    mask = False
    for col in ("product", "manufacturer", "reference", "location", "brand_name"):
        mask = mask | filtered[col].fillna("").astype(str).str.lower().str.contains(
            needle, na=False
        )
    filtered = filtered[mask]
if verdicts:
    filtered = filtered[filtered["verdict"].isin(verdicts)]
if cats:
    filtered = filtered[filtered["product_category"].isin(cats)]
if inspectors:
    filtered = filtered[filtered["inspector"].isin(inspectors)]
if imported_only:
    filtered = filtered[filtered["is_imported"]]
if hide_demo:
    filtered = filtered[~filtered["is_demo"]]

filtered = filtered[
    filtered["compliance_score"].between(score_range[0], score_range[1])
]
if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
    start, end = date_range
    dates = filtered["created_at"].dt.date
    filtered = filtered[(dates >= start) & (dates <= end)]

st.caption(f"Showing {len(filtered)} of {len(df)} inspections.")

if filtered.empty:
    c.empty_state("Nothing matches", "Adjust the filters above.", icon="🔍")
    c.app_footer()
    st.stop()

# --------------------------------------------------------------------------- #
# Table
# --------------------------------------------------------------------------- #
table = filtered[[
    "reference", "product", "manufacturer", "product_category", "verdict",
    "compliance_score", "inspector", "location", "created_at", "is_demo",
]].copy()
table["created_at"] = table["created_at"].dt.strftime("%d %b %Y %H:%M")
table["product_category"] = table["product_category"].str.replace("_", " ").str.title()
table["verdict"] = table["verdict"].str.replace("_", " ").str.title()
table.columns = [
    "Reference", "Product", "Manufacturer", "Category", "Verdict",
    "Score", "Inspector", "Location", "Analysed", "Demo",
]

st.dataframe(
    table,
    hide_index=True,
    use_container_width=True,
    height=330,
    column_config={
        "Score": st.column_config.ProgressColumn(
            "Score", min_value=0, max_value=100, format="%.0f"
        ),
        "Demo": st.column_config.CheckboxColumn("Demo data"),
    },
)

st.divider()

# --------------------------------------------------------------------------- #
# Detail
# --------------------------------------------------------------------------- #
st.subheader("Open an inspection record")

options = filtered["id"].tolist()
labels = {
    int(r["id"]): f"{r['reference']} — {r['product']} ({r['verdict'].replace('_', ' ').title()})"
    for _, r in filtered.iterrows()
}
chosen = st.selectbox(
    "Inspection", options, format_func=lambda i: labels.get(int(i), str(i))
)

inspection = load_inspection(int(chosen))
if inspection is None:
    st.error("That inspection no longer exists.", icon="🚫")
    c.app_footer()
    st.stop()

set_active_inspection(int(chosen))

if inspection.is_demo:
    c.demo_banner()

c.verdict_banner(
    inspection.verdict,
    inspection.compliance_score,
    f"{inspection.reference} · analysed {inspection.created_at:%d %B %Y at %H:%M} "
    f"by {inspection.inspector.full_name if inspection.inspector else 'Unassigned'}",
)

st.write("")
c.metric_row([
    ("Completeness", f"{inspection.completeness_score:.0f}", "Declarations present", BRAND),
    ("Content", f"{inspection.content_score:.0f}", "Values well-formed", BRAND),
    ("Readability", f"{inspection.readability_score:.0f}", "Machine indicator", BRAND),
    ("Consistency", f"{inspection.consistency_score:.0f}", "Across sources", BRAND),
    ("Analysis time", f"{inspection.processing_ms} ms", "OCR to rule engine", "#0891B2"),
])

images = inspection_images(int(chosen))
declarations = inspection_declarations(int(chosen))
checks = inspection_checks(int(chosen))
violations = inspection_violations(int(chosen))

tabs = st.tabs([
    "🖼️ Images & OCR", "🏷️ Declarations", "📜 Checks",
    f"🚨 Findings ({len(violations)})", "ℹ️ Record",
])

with tabs[0]:
    if not images:
        st.info("No images stored for this inspection.", icon="ℹ️")
    for image in images:
        st.markdown(f"**{image.category.replace('_', ' ').title()}** — {image.filename}")
        img_col, meta_col = st.columns([1.4, 1], gap="large")
        with img_col:
            view = st.radio(
                "View", ["Original", "Processed"], horizontal=True,
                key=f"view_{image.id}", label_visibility="collapsed",
            )
            data = image.image_data if view == "Original" else (
                image.processed_data or image.image_data
            )
            st.image(data, use_container_width=True)
        with meta_col:
            st.markdown(
                f"""<div class="mg-card">
                <div style="font-size:.79rem;line-height:1.85;color:{MUTED}">
                    Dimensions: {image.width} × {image.height} px<br>
                    File size: {image.size_bytes / 1024:.0f} KB<br>
                    Quality: <b>{image.quality_score:.0f}/100</b><br>
                    Sharpness: {image.blur_score:.0f} · Contrast: {image.contrast_score:.0f}<br>
                    Brightness: {image.brightness_score:.0f} · Skew: {image.skew_angle:+.1f}°<br>
                    SHA-256: <code style="font-size:.68rem">{image.sha256[:24]}…</code>
                </div></div>""",
                unsafe_allow_html=True,
            )
        ocr_rows = image_ocr(image.id)
        with st.expander(f"OCR output — {len(ocr_rows)} text regions"):
            st.dataframe(
                [
                    {
                        "#": r.line_index, "Text": r.text,
                        "Confidence": f"{r.confidence:.0%}",
                        "Bounding box": f"({r.x1}, {r.y1}) – ({r.x2}, {r.y2})",
                        "Char height (px)": f"{r.char_height_px:.1f}",
                    }
                    for r in ocr_rows
                ],
                hide_index=True, use_container_width=True,
            )
        st.divider()

with tabs[1]:
    if not declarations:
        st.info("No declarations were extracted.", icon="ℹ️")
    for d in declarations:
        try:
            label = DeclarationField(d.field).label
        except ValueError:
            label = d.field
        c.declaration_row(
            label, d.value,
            "PASS" if d.is_present else "FAIL",
            f"{d.confidence:.0%} confidence · {d.source.replace('_', ' ').title()}"
            + (f" · raw: “{d.raw_text[:60]}”" if d.raw_text else ""),
        )

with tabs[2]:
    rows = []
    for check in checks:
        rule = get_rule(check.rule_id) or {}
        rows.append({
            "Rule": check.rule_id,
            "Requirement": rule.get("title", ""),
            "Legal reference": rule.get("legal_reference", ""),
            "Applicability": check.applicability.replace("_", " ").title(),
            "Result": check.result.replace("_", " ").title(),
            "Detected": check.detected,
            "Confidence": f"{check.confidence:.0%}",
        })
    st.dataframe(rows, hide_index=True, use_container_width=True, height=440)

with tabs[3]:
    if not violations:
        st.success("No findings were raised for this inspection.", icon="✅")
    for v in violations:
        rule = get_rule(v.rule_id) or {}
        with st.container(border=True):
            head, badge = st.columns([3, 1])
            head.markdown(f"**{rule.get('title', v.rule_id)}**")
            badge.markdown(
                c.severity_badge(v.severity) + " " + c.status_badge(v.status),
                unsafe_allow_html=True,
            )
            c.rule_reference(v.rule_id, v.legal_reference)
            st.markdown(
                f"<div style='font-size:.83rem;margin-top:6px'>{v.reason}</div>",
                unsafe_allow_html=True,
            )
            detail, evidence = st.columns([1.3, 1], gap="large")
            with detail:
                st.markdown(
                    f"<div style='font-size:.81rem;color:{MUTED};line-height:1.7'>"
                    f"<b>Requirement:</b> {v.expected}<br>"
                    f"<b>Detected:</b> {v.detected or '—'}<br>"
                    f"<b>Recommended action:</b> {v.recommended_action or '—'}</div>",
                    unsafe_allow_html=True,
                )
            with evidence:
                for ev in v.evidence[:1]:
                    if ev.crop_data:
                        st.image(ev.crop_data, caption=ev.caption, use_container_width=True)
            if v.decisions:
                st.caption(
                    "Latest decision: "
                    + max(v.decisions, key=lambda d: d.created_at).decision
                )

with tabs[4]:
    st.markdown(
        f"""<div class="mg-card">
        <div style="font-size:.86rem;line-height:1.95">
        <b>Reference:</b> {inspection.reference}<br>
        <b>Status:</b> {inspection.status.title()}<br>
        <b>Verdict:</b> {inspection.verdict.replace('_', ' ').title()}<br>
        <b>Product:</b> {inspection.product.display_name if inspection.product else '—'}<br>
        <b>Category:</b> {inspection.product_category.replace('_', ' ').title()}
            (confidence {inspection.category_confidence:.0%})<br>
        <b>Imported:</b> {'Yes' if inspection.is_imported else 'No'}<br>
        <b>Location:</b> {inspection.location or '—'}<br>
        <b>Inspector:</b> {inspection.inspector.full_name if inspection.inspector else '—'}<br>
        <b>Ruleset version:</b> {inspection.ruleset_version}<br>
        <b>OCR engine:</b> {inspection.ocr_engine}<br>
        <b>LLM assist:</b> {'Enabled' if inspection.llm_assisted else 'Disabled'}<br>
        <b>Remarks:</b> {inspection.remarks or '—'}
        </div></div>""",
        unsafe_allow_html=True,
    )

    st.write("")
    action_cols = st.columns([1, 1, 1])
    if action_cols[0].button("📄 Generate report", use_container_width=True, type="primary"):
        st.switch_page("metriguard/app_pages/reports.py")
    if action_cols[1].button("🚨 Review findings", use_container_width=True):
        st.switch_page("metriguard/app_pages/violations.py")

    if has_permission("inspection.delete"):
        with action_cols[2].popover("🗑️ Delete", use_container_width=True):
            st.warning(
                "Deleting removes the inspection, its images, OCR output, findings "
                "and evidence permanently.",
                icon="⚠️",
            )
            if st.button("Confirm deletion", type="primary"):
                delete_inspection(
                    int(chosen), username=user["username"] if user else "unknown"
                )
                st.success("Inspection deleted.", icon="✅")
                st.rerun()

c.app_footer()
