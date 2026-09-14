"""Report generation and the report archive."""

from __future__ import annotations

import streamlit as st

from metriguard.core.repository import (
    inspection_violations, inspections_df, load_inspection, load_report,
    reports_df, save_report,
)
from metriguard.reporting.data import LEGAL_DISCLAIMER, build_report_payload
from metriguard.reporting.docx_report import generate_docx
from metriguard.reporting.pdf import generate_pdf
from metriguard.ui import components as c
from metriguard.ui.state import active_inspection_id, current_user, require_permission
from metriguard.ui.theme import BRAND, MUTED

user = current_user()

c.masthead(
    "Reports",
    "Generate professional compliance reports in PDF and editable DOCX, complete "
    "with photographs, evidence crops and review decisions.",
    chips=["PDF", "Editable DOCX", "Evidence embedded"],
)

if not require_permission("report.generate"):
    c.app_footer()
    st.stop()

df = inspections_df(include_demo=True)

if df.empty:
    c.empty_state("No inspections to report on", "Run an inspection first.", icon="📄")
    c.app_footer()
    st.stop()

tab_generate, tab_archive = st.tabs(["📄 Generate", "🗄️ Report archive"])

# --------------------------------------------------------------------------- #
# Generate
# --------------------------------------------------------------------------- #
with tab_generate:
    labels = {
        int(r["id"]): (
            f"{r['reference']} — {r['product']} "
            f"({r['verdict'].replace('_', ' ').title()}, {r['compliance_score']:.0f}/100)"
        )
        for _, r in df.iterrows()
    }
    options = list(labels.keys())
    preselected = active_inspection_id()
    index = options.index(preselected) if preselected in options else 0

    inspection_id = st.selectbox(
        "Inspection", options, index=index,
        format_func=lambda i: labels.get(int(i), str(i)),
    )

    inspection = load_inspection(int(inspection_id))
    violations = inspection_violations(int(inspection_id))

    if inspection is None:
        st.error("That inspection no longer exists.", icon="🚫")
        st.stop()

    if inspection.is_demo:
        st.warning(
            "This inspection is synthetic demonstration data. Reports generated from "
            "it are watermarked accordingly.",
            icon="🎬",
        )

    preview_col, action_col = st.columns([1.5, 1], gap="large")

    with preview_col:
        c.verdict_banner(
            inspection.verdict, inspection.compliance_score,
            f"{inspection.reference} · {inspection.created_at:%d %B %Y at %H:%M}",
        )
        st.write("")
        st.markdown("##### The report will contain")
        st.markdown(
            f"""
- Inspection particulars — reference, date, officer, location, ruleset version
- Compliance indicator with its four published components
- Every extracted declaration with confidence and provenance
- **Rule-by-rule assessment** of every evaluated rule, with legal references and
  applicability reasoning
- **{len(violations)} finding(s)** with requirement, detection, basis and recommended action
- **Embedded evidence crops** from the original photographs
- Human review decisions and inspector comments
- Package photographs with quality metrics
- Officer's declaration block and signature area
- Legal disclaimer
            """
        )
        with st.expander("Legal disclaimer printed on every report"):
            st.markdown(f'<div class="mg-legal">{LEGAL_DISCLAIMER}</div>',
                        unsafe_allow_html=True)

    with action_col:
        st.markdown("##### Generate")
        st.caption(
            "Reports are archived against the inspection so they can be retrieved later."
        )

        generated_by = st.text_input(
            "Report prepared by",
            value=user["full_name"] if user else "",
        )

        if st.button("📕 Generate PDF report", type="primary", use_container_width=True):
            with st.spinner("Building the PDF…"):
                try:
                    payload = build_report_payload(
                        int(inspection_id), generated_by=generated_by
                    )
                    data = generate_pdf(payload)
                    filename = f"MetriGuard_Report_{payload.reference}.pdf"
                    save_report(
                        int(inspection_id), fmt="PDF", filename=filename,
                        data=data, generated_by=generated_by or "unknown",
                    )
                    st.session_state["mg_last_pdf"] = (filename, data)
                    st.success(f"PDF generated ({len(data) / 1024:.0f} KB).", icon="✅")
                except Exception as exc:
                    st.error(f"PDF generation failed: {exc}", icon="🚫")

        if "mg_last_pdf" in st.session_state:
            filename, data = st.session_state["mg_last_pdf"]
            st.download_button(
                "⬇️ Download PDF", data=data, file_name=filename,
                mime="application/pdf", use_container_width=True,
            )

        st.write("")
        if st.button("📘 Generate editable DOCX", use_container_width=True):
            with st.spinner("Building the DOCX…"):
                try:
                    payload = build_report_payload(
                        int(inspection_id), generated_by=generated_by
                    )
                    data = generate_docx(payload)
                    filename = f"MetriGuard_Report_{payload.reference}.docx"
                    save_report(
                        int(inspection_id), fmt="DOCX", filename=filename,
                        data=data, generated_by=generated_by or "unknown",
                    )
                    st.session_state["mg_last_docx"] = (filename, data)
                    st.success(f"DOCX generated ({len(data) / 1024:.0f} KB).", icon="✅")
                except Exception as exc:
                    st.error(f"DOCX generation failed: {exc}", icon="🚫")

        if "mg_last_docx" in st.session_state:
            filename, data = st.session_state["mg_last_docx"]
            st.download_button(
                "⬇️ Download DOCX", data=data, file_name=filename,
                mime=(
                    "application/vnd.openxmlformats-officedocument"
                    ".wordprocessingml.document"
                ),
                use_container_width=True,
            )

# --------------------------------------------------------------------------- #
# Archive
# --------------------------------------------------------------------------- #
with tab_archive:
    archive = reports_df()

    if archive.empty:
        c.empty_state(
            "No reports generated yet",
            "Generated reports are archived here for retrieval.",
            icon="🗄️",
        )
    else:
        c.metric_row([
            ("Reports", len(archive), "Total generated", BRAND),
            ("PDF", int((archive["fmt"] == "PDF").sum()), "", "#B3261E"),
            ("DOCX", int((archive["fmt"] == "DOCX").sum()), "", "#1D4ED8"),
            ("Total size", f"{archive['size_bytes'].sum() / 1e6:.1f} MB", "", "#0891B2"),
        ])

        st.write("")
        display = archive[[
            "report_ref", "inspection_ref", "fmt", "filename",
            "size_bytes", "generated_by", "created_at",
        ]].copy()
        display["created_at"] = display["created_at"].dt.strftime("%d %b %Y %H:%M")
        display["size_bytes"] = (display["size_bytes"] / 1024).round(0).astype(int)
        display.columns = [
            "Report", "Inspection", "Format", "Filename", "Size (KB)",
            "Prepared by", "Generated",
        ]
        st.dataframe(display, hide_index=True, use_container_width=True)

        st.markdown("##### Retrieve a report")
        labels = {
            int(r["id"]): f"{r['report_ref']} · {r['filename']}"
            for _, r in archive.iterrows()
        }
        report_id = st.selectbox(
            "Report", list(labels.keys()),
            format_func=lambda i: labels.get(int(i), str(i)),
        )
        report = load_report(int(report_id))
        if report and report.file_data:
            st.download_button(
                f"⬇️ Download {report.filename}",
                data=report.file_data,
                file_name=report.filename,
                mime=(
                    "application/pdf" if report.fmt == "PDF"
                    else "application/vnd.openxmlformats-officedocument"
                         ".wordprocessingml.document"
                ),
                use_container_width=True,
            )
        elif report:
            st.warning("The archived file is no longer available.", icon="⚠️")

c.app_footer()
