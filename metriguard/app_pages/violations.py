"""Violations queue and human review.

The AI flags. The inspector decides. Every decision is recorded against the
finding and written to the audit log.
"""

from __future__ import annotations

import streamlit as st

from metriguard.compliance.engine import get_rule
from metriguard.core.enums import Severity, ViolationStatus
from metriguard.core.repository import (
    add_manual_evidence, load_violation, record_review_decision, violations_df,
)
from metriguard.ui import components as c
from metriguard.ui.state import current_user, has_permission
from metriguard.ui.theme import MUTED, severity_color

user = current_user()

c.masthead(
    "Violations",
    "Review findings raised by the rule engine. Automated findings are indicative; "
    "the inspector's decision is authoritative.",
    chips=["AI flags · Inspector decides", "Every decision audited"],
)

df = violations_df(include_demo=True)

if df.empty:
    c.empty_state(
        "No findings recorded",
        "Run an inspection to populate the violations queue.",
        icon="✅",
    )
    c.app_footer()
    st.stop()

# --------------------------------------------------------------------------- #
# Filters
# --------------------------------------------------------------------------- #
with st.container(border=True):
    row1 = st.columns([1, 1, 1, 1])
    severities = row1[0].multiselect(
        "Severity", [s.value for s in Severity],
        default=[Severity.CRITICAL.value, Severity.HIGH.value, Severity.MEDIUM.value,
                 Severity.LOW.value, Severity.INFO.value],
    )
    statuses = row1[1].multiselect(
        "Status", [s.value for s in ViolationStatus],
        default=[ViolationStatus.AI_FLAGGED.value,
                 ViolationStatus.UNDER_REVIEW.value,
                 ViolationStatus.REQUIRES_FIELD_VERIFICATION.value],
        format_func=lambda s: s.replace("_", " ").title(),
    )
    categories = row1[2].multiselect(
        "Requirement category", sorted(df["category"].replace("", "Other").unique())
    )
    search = row1[3].text_input("Search", placeholder="Product, rule, manufacturer…")

filtered = df.copy()
if severities:
    filtered = filtered[filtered["severity"].isin(severities)]
if statuses:
    filtered = filtered[filtered["status"].isin(statuses)]
if categories:
    filtered = filtered[filtered["category"].replace("", "Other").isin(categories)]
if search:
    needle = search.lower()
    mask = (
        filtered["product"].str.lower().str.contains(needle, na=False)
        | filtered["rule_title"].str.lower().str.contains(needle, na=False)
        | filtered["rule_id"].str.lower().str.contains(needle, na=False)
        | filtered["manufacturer"].fillna("").str.lower().str.contains(needle, na=False)
    )
    filtered = filtered[mask]

order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
filtered = filtered.assign(rank=filtered["severity"].map(order)).sort_values(
    ["rank", "created_at"], ascending=[True, False]
)

st.caption(f"Showing {len(filtered)} of {len(df)} findings.")

c.metric_row([
    ("Critical", int((df["severity"] == "CRITICAL").sum()), "", severity_color("CRITICAL")),
    ("High", int((df["severity"] == "HIGH").sum()), "", severity_color("HIGH")),
    ("Medium", int((df["severity"] == "MEDIUM").sum()), "", severity_color("MEDIUM")),
    ("Low / Info",
     int(df["severity"].isin(["LOW", "INFO"]).sum()), "", severity_color("LOW")),
    ("Confirmed", int((df["status"] == "CONFIRMED").sum()),
     "Upheld by an inspector", "#B3261E"),
])

st.divider()

if filtered.empty:
    c.empty_state("Nothing matches", "Adjust the filters above.", icon="🔍")
    c.app_footer()
    st.stop()

# --------------------------------------------------------------------------- #
# Queue + detail
# --------------------------------------------------------------------------- #
queue_col, detail_col = st.columns([1, 1.45], gap="large")

with queue_col:
    st.subheader("Queue")
    page_size = 12
    total_pages = max(1, (len(filtered) + page_size - 1) // page_size)
    page_num = st.number_input(
        "Page", min_value=1, max_value=total_pages, value=1, step=1,
        label_visibility="collapsed",
    ) if total_pages > 1 else 1
    window = filtered.iloc[(page_num - 1) * page_size: page_num * page_size]

    for _, row in window.iterrows():
        selected = st.session_state.get("mg_focus_violation_id") == row["id"]
        with st.container(border=True):
            head, badge = st.columns([2.6, 1])
            head.markdown(f"**{row['rule_title']}**")
            badge.markdown(c.severity_badge(row["severity"]), unsafe_allow_html=True)
            st.markdown(
                f"<div style='font-size:.77rem;color:{MUTED}'>"
                f"{row['product']} · {row['inspection_ref']}<br>"
                f"<span class='mg-rule-ref'>{row['rule_id']}</span> · "
                f"{row['created_at']:%d %b %Y}</div>",
                unsafe_allow_html=True,
            )
            st.markdown(c.status_badge(row["status"]), unsafe_allow_html=True)
            if st.button(
                "Open evidence chain" if not selected else "● Currently open",
                key=f"open_{row['id']}", use_container_width=True,
                disabled=selected,
            ):
                st.session_state["mg_focus_violation_id"] = int(row["id"])
                st.rerun()

    if total_pages > 1:
        st.caption(f"Page {page_num} of {total_pages}")

with detail_col:
    st.subheader("Evidence chain")

    focus_id = st.session_state.get("mg_focus_violation_id")
    if focus_id is None:
        c.empty_state(
            "Select a finding",
            "Open a finding from the queue to see its full evidence chain: the "
            "original image, the highlighted region, the OCR text, the extracted "
            "value, the applicable rule and the validation result.",
            icon="🔗",
        )
    else:
        violation = load_violation(int(focus_id))
        if violation is None:
            st.error("That finding no longer exists.", icon="🚫")
        else:
            rule = get_rule(violation.rule_id) or {}

            c.evidence_chain(active="Inspector decision")

            st.markdown(
                f"""<div class="mg-card mg-card--accent">
                <div style="display:flex;justify-content:space-between;gap:10px;
                            align-items:flex-start">
                    <div>
                        <div style="font-weight:700;font-size:1.02rem">
                            {rule.get('title', violation.rule_id)}</div>
                        <div class="mg-rule-ref" style="margin-top:2px">
                            {violation.violation_ref} · {violation.rule_id}</div>
                    </div>
                    <div>{c.severity_badge(violation.severity)}</div>
                </div>
                <div style="font-size:.79rem;color:{MUTED};margin-top:7px">
                    {violation.legal_reference}</div>
                </div>""",
                unsafe_allow_html=True,
            )

            st.write("")
            tab_finding, tab_evidence, tab_rule, tab_history = st.tabs(
                ["Finding", "Evidence", "Rule", "Review history"]
            )

            with tab_finding:
                st.markdown(
                    f"""<div style="font-size:.87rem;line-height:1.8">
                    <b>Status:</b> {violation.status.replace('_', ' ').title()}<br>
                    <b>Declaration:</b> {violation.field.replace('_', ' ').title() or '—'}<br>
                    <b>Requirement:</b> {violation.expected}<br>
                    <b>Detected:</b> {violation.detected or '—'}<br>
                    <b>Basis of finding:</b> {violation.reason}<br>
                    <b>Recommended action:</b> {violation.recommended_action or '—'}
                    </div>""",
                    unsafe_allow_html=True,
                )
                st.write("")
                c.confidence_bar(violation.confidence, "Automated confidence")

            with tab_evidence:
                if not violation.evidence:
                    st.info("No evidence image is attached to this finding.", icon="ℹ️")
                for ev in violation.evidence:
                    if ev.crop_data:
                        st.image(
                            ev.crop_data, caption=ev.caption, use_container_width=True
                        )
                    else:
                        st.caption(ev.caption)
                    if ev.snippet:
                        st.markdown(
                            f"<div style='font-size:.79rem;color:{MUTED}'>"
                            f"<b>OCR text:</b> {ev.snippet[:400]}</div>",
                            unsafe_allow_html=True,
                        )
                    if ev.is_user_supplied:
                        st.caption("📎 Supplied by an inspector")
                    st.divider()

                if has_permission("violation.review"):
                    with st.expander("📎 Attach supporting evidence"):
                        extra = st.file_uploader(
                            "Photograph or document image",
                            type=["jpg", "jpeg", "png", "webp"],
                            key=f"eu_{violation.id}",
                        )
                        caption = st.text_input(
                            "Caption", key=f"ec_{violation.id}",
                            placeholder="e.g. Field photograph of the MRP panel",
                        )
                        if extra and st.button("Attach", key=f"eb_{violation.id}"):
                            add_manual_evidence(
                                violation.id, caption=caption,
                                data=extra.getvalue(),
                                uploaded_by=user["username"] if user else "unknown",
                            )
                            st.success("Evidence attached.", icon="✅")
                            st.rerun()

            with tab_rule:
                st.markdown(f"**{rule.get('title', violation.rule_id)}**")
                c.rule_reference(violation.rule_id, rule.get("legal_reference", ""))
                st.write("")
                st.markdown(f"**Requirement**\n\n{rule.get('requirement', '—')}")
                st.markdown(f"**Applicability**\n\n{rule.get('applicability', '—')}")
                st.markdown(
                    f"**Severity:** {rule.get('severity', '—')} · "
                    f"**Category:** {rule.get('category', '—')} · "
                    f"**Ruleset version:** {rule.get('version', '—')}"
                )
                st.caption(f"Source: {rule.get('source', '—')}")

            with tab_history:
                if not violation.decisions:
                    st.caption("No inspector decision has been recorded yet.")
                for decision in sorted(violation.decisions, key=lambda d: d.created_at):
                    st.markdown(
                        f"""<div class="mg-card" style="margin-bottom:7px;padding:11px 14px">
                        <div style="font-weight:650;font-size:.86rem">
                            {decision.decision}</div>
                        <div style="font-size:.76rem;color:{MUTED}">
                            {decision.reviewer_name or 'Unknown'} ·
                            {decision.created_at:%d %b %Y %H:%M}</div>
                        {'<div style="font-size:.82rem;margin-top:5px">'
                         + decision.comment + '</div>' if decision.comment else ''}
                        </div>""",
                        unsafe_allow_html=True,
                    )

            # ---- Inspector decision ---------------------------------------- #
            st.divider()
            st.markdown("##### Inspector decision")

            if not has_permission("violation.review"):
                st.info(
                    "Your role does not permit reviewing findings. This view is read-only.",
                    icon="🔒",
                )
            else:
                comment = st.text_area(
                    "Comment (recorded against the decision)",
                    key=f"cm_{violation.id}",
                    placeholder="Reasoning, field observations, action taken…",
                    height=88,
                )

                decision_cols = st.columns(3)
                actions = [
                    ("✓ Confirm violation", ViolationStatus.CONFIRMED,
                     "Confirmed by inspector", "primary"),
                    ("✕ Dismiss", ViolationStatus.DISMISSED,
                     "Dismissed by inspector", "secondary"),
                    ("⚠ Requires field verification",
                     ViolationStatus.REQUIRES_FIELD_VERIFICATION,
                     "Referred for field verification", "secondary"),
                ]
                for col, (label, status, decision_text, kind) in zip(decision_cols, actions):
                    if col.button(
                        label, key=f"act_{status.value}_{violation.id}",
                        use_container_width=True, type=kind,
                    ):
                        record_review_decision(
                            violation.id,
                            decision=decision_text,
                            new_status=status,
                            reviewer_id=user["id"] if user else None,
                            reviewer_name=user["full_name"] if user else "Unknown",
                            comment=comment,
                        )
                        st.success(
                            f"Recorded: {status.label}.", icon="✅"
                        )
                        st.rerun()

                if st.button(
                    "📝 Record a comment without changing the status",
                    key=f"note_{violation.id}", use_container_width=True,
                ):
                    if not comment.strip():
                        st.warning("Enter a comment first.", icon="⚠️")
                    else:
                        record_review_decision(
                            violation.id,
                            decision="Comment recorded",
                            new_status=ViolationStatus(violation.status),
                            reviewer_id=user["id"] if user else None,
                            reviewer_name=user["full_name"] if user else "Unknown",
                            comment=comment,
                        )
                        st.success("Comment recorded.", icon="✅")
                        st.rerun()

c.app_footer()
