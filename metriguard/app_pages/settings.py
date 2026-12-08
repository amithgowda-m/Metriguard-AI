"""Settings, user administration, audit trail and system information."""

from __future__ import annotations

import streamlit as st

from metriguard.core.config import (
    APP_NAME, APP_VERSION, RULESET_VERSION, get_settings,
)
from metriguard.core.database import session_scope
from metriguard.core.enums import ROLE_PERMISSIONS, Role
from metriguard.core.repository import audit_df, users_df
from metriguard.core.security import create_user
from metriguard.ui import components as c
from metriguard.ui.state import current_user, has_permission
from metriguard.ui.theme import BRAND, MUTED

user = current_user()
settings = get_settings()

c.masthead(
    "Settings",
    "System configuration, access control, audit trail and deployment information.",
    chips=[f"v{APP_VERSION}", f"Ruleset {RULESET_VERSION}", settings.app_env],
)

tabs = st.tabs([
    "⚙️ System", "👥 Users & roles", "📋 Audit trail", "🎬 Demo data", "🛡️ Security"
])

# --------------------------------------------------------------------------- #
# System
# --------------------------------------------------------------------------- #
with tabs[0]:
    left, right = st.columns(2, gap="large")

    with left:
        st.markdown("##### Pipeline configuration")
        st.markdown(
            f"""<div class="mg-card">
            <div style="font-size:.84rem;line-height:2">
            <b>Application:</b> {APP_NAME} v{APP_VERSION}<br>
            <b>Environment:</b> {settings.app_env}<br>
            <b>Ruleset:</b> {RULESET_VERSION}<br>
            <b>Database:</b> <code style="font-size:.74rem">{settings.database_url}</code><br>
            <b>Max upload size:</b> {settings.max_upload_mb} MB<br>
            <b>Accepted formats:</b> {', '.join(settings.allowed_image_types).upper()}<br>
            <b>OCR minimum confidence:</b> {settings.ocr_min_confidence:.0%}<br>
            <b>OCR analysis resolution:</b> {settings.ocr_max_side_px} px (longest side)
            </div></div>""",
            unsafe_allow_html=True,
        )

        st.markdown("##### Optional LLM assist")
        if settings.llm_enabled:
            st.success(
                f"Enabled — provider `{settings.provider}`, model `{settings.model}`.",
                icon="🤖",
            )
        else:
            st.info(
                "Disabled. All detection, extraction and compliance checking run "
                "entirely offline on the deterministic engine.",
                icon="🔌",
            )
        c.legal_note(
            "The language model, when enabled, may only propose values for "
            "declarations the deterministic extractor did not find, and each "
            "proposal must appear verbatim in the OCR text. It is never asked "
            "whether a product is compliant, and its output never overrides a rule."
        )

    with right:
        st.markdown("##### Perception & Custom ML stack")
        st.markdown(
            """<div class="mg-card">
            <div style="font-size:.84rem;line-height:2">
            <b>OCR engine:</b> CustomML-OCR (MLP / scikit-learn)<br>
            <b>Field retriever:</b> CustomML-FieldRetriever-v1 (TF-IDF + LogisticRegression)<br>
            <b>Model delivery:</b> trained locally from scratch — zero pretrained third-party models<br>
            <b>Preprocessing:</b> resize, deskew, CLAHE, bilateral denoise, unsharp mask<br>
            <b>Computer vision:</b> OpenCV (headless)<br>
            <b>Coordinate integrity:</b> boxes mapped back to original pixels
            </div></div>""",
            unsafe_allow_html=True,
        )

        st.markdown("##### Persistence on Streamlit Community Cloud")
        c.note(
            "Streamlit Community Cloud containers have an ephemeral filesystem. The "
            "SQLite database is recreated and re-seeded whenever the app restarts or "
            "is redeployed, so inspections recorded during a session are not "
            "guaranteed to persist indefinitely. For production use, point "
            "DATABASE_URL at a managed PostgreSQL instance and store images in object "
            "storage — the data layer is written against SQLAlchemy specifically to "
            "make that swap a configuration change."
        )

        st.markdown("##### Scoring methodology")
        st.markdown(
            """
| Component | Weight |
| --- | --- |
| Declaration completeness | 40% |
| Content validation | 25% |
| Readability indicator | 20% |
| Cross-source consistency | 15% |

A severity penalty is then subtracted for failed checks. Pass counts full,
human-review counts half, failure counts zero; rules that do not apply are excluded.
            """
        )

# --------------------------------------------------------------------------- #
# Users
# --------------------------------------------------------------------------- #
with tabs[1]:
    st.markdown("##### Role capabilities")
    rows = []
    all_permissions = sorted({p for perms in ROLE_PERMISSIONS.values() for p in perms})
    for role, permissions in ROLE_PERMISSIONS.items():
        row = {"Role": role.label}
        row.update({p: ("✓" if p in permissions else "") for p in all_permissions})
        rows.append(row)
    st.dataframe(rows, hide_index=True, use_container_width=True)

    st.markdown("##### User accounts")
    users = users_df()
    if not users.empty:
        display = users[[
            "username", "full_name", "role", "designation", "jurisdiction",
            "is_active", "last_login_at",
        ]].copy()
        display["role"] = display["role"].str.replace("_", " ").str.title()
        display["last_login_at"] = display["last_login_at"].apply(
            lambda v: v.strftime("%d %b %Y %H:%M") if v is not None and v == v else "Never"
        )
        display.columns = [
            "Username", "Name", "Role", "Designation", "Jurisdiction",
            "Active", "Last sign-in",
        ]
        st.dataframe(display, hide_index=True, use_container_width=True)

    if has_permission("users.manage"):
        st.markdown("##### Create an account")
        with st.form("create_user"):
            cols = st.columns(2)
            username = cols[0].text_input("Username")
            password = cols[1].text_input("Password", type="password")
            cols = st.columns(2)
            full_name = cols[0].text_input("Full name")
            email = cols[1].text_input("Email")
            cols = st.columns(3)
            role = cols[0].selectbox(
                "Role", list(Role), format_func=lambda r: r.label
            )
            designation = cols[1].text_input("Designation")
            jurisdiction = cols[2].text_input("Jurisdiction")

            if st.form_submit_button("Create account", type="primary"):
                try:
                    with session_scope() as session:
                        create_user(
                            session, username=username, password=password,
                            full_name=full_name, role=role, email=email,
                            designation=designation, jurisdiction=jurisdiction,
                        )
                    st.success(f"Account '{username}' created.", icon="✅")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc), icon="🚫")
    else:
        st.info("Your role does not permit managing user accounts.", icon="🔒")

# --------------------------------------------------------------------------- #
# Audit
# --------------------------------------------------------------------------- #
with tabs[2]:
    if not has_permission("audit.view"):
        st.info("Your role does not permit viewing the audit trail.", icon="🔒")
    else:
        st.markdown("##### Audit trail")
        st.caption(
            "Every sign-in, inspection, review decision and report generation is "
            "recorded with the acting user and a timestamp."
        )
        audit = audit_df(limit=500)
        if audit.empty:
            c.empty_state("No audit records", "Activity will appear here.", icon="📋")
        else:
            cols = st.columns([1, 1, 2])
            actions = cols[0].multiselect(
                "Action", sorted(audit["action"].unique())
            )
            usernames = cols[1].multiselect(
                "User", sorted(audit["username"].dropna().unique())
            )
            search = cols[2].text_input("Search detail", placeholder="Reference, note…")

            filtered = audit.copy()
            if actions:
                filtered = filtered[filtered["action"].isin(actions)]
            if usernames:
                filtered = filtered[filtered["username"].isin(usernames)]
            if search:
                filtered = filtered[
                    filtered["detail"].fillna("").str.lower().str.contains(
                        search.lower(), na=False
                    )
                ]

            display = filtered.copy()
            display["created_at"] = display["created_at"].dt.strftime("%d %b %Y %H:%M:%S")
            display.columns = ["Timestamp", "User", "Action", "Entity", "Entity ID", "Detail"]
            st.dataframe(
                display, hide_index=True, use_container_width=True, height=460
            )
            st.caption(f"Showing {len(filtered)} of {len(audit)} records (latest 500).")

# --------------------------------------------------------------------------- #
# Demo data
# --------------------------------------------------------------------------- #
with tabs[3]:
    st.markdown("##### Demonstration data")
    c.demo_banner()

    st.markdown(
        """
The five built-in scenarios are analysed through the **real** pipeline — genuine
OCR on synthetically generated label images, and genuine rule evaluation. Nothing
is pre-computed or hard-coded.

A short synthetic inspection history is derived from those results so the
dashboard and analytics pages have meaningful trends on a fresh deployment.
Those derived records are labelled `SYNTHETIC_HISTORY`.
        """
    )

    from metriguard.demo.generator import cached_scenarios

    for scenario in cached_scenarios():
        with st.container(border=True):
            st.markdown(f"**{scenario.title}**")
            st.caption(scenario.description)
            st.markdown(
                f"<span class='mg-chip'>{scenario.expected}</span>",
                unsafe_allow_html=True,
            )

    if has_permission("settings.manage"):
        st.divider()
        st.markdown("##### Manage")
        cols = st.columns(2)

        with cols[0].popover("🗑️ Remove all demo data", use_container_width=True):
            st.warning(
                "This deletes every inspection marked as demo data, along with its "
                "images, findings and evidence.",
                icon="⚠️",
            )
            if st.button("Confirm removal", type="primary"):
                from metriguard.demo.seed import clear_demo_data

                removed = clear_demo_data()
                st.success(f"Removed {removed} demo inspection(s).", icon="✅")
                st.rerun()

        with cols[1].popover("♻️ Re-seed demo data", use_container_width=True):
            st.info(
                "Runs the five scenarios through the live pipeline again. Takes a "
                "few seconds.",
                icon="ℹ️",
            )
            if st.button("Re-seed now", type="primary"):
                from metriguard.demo.seed import seed_demo_data

                with st.spinner("Running the pipeline over the demo scenarios…"):
                    created = seed_demo_data(force=True)
                st.success(f"Seeded {created} inspection(s).", icon="✅")
                st.rerun()

# --------------------------------------------------------------------------- #
# Security
# --------------------------------------------------------------------------- #
with tabs[4]:
    st.markdown("##### Security posture")

    left, right = st.columns(2, gap="large")

    with left:
        st.markdown("**Implemented**")
        st.markdown(
            """
- bcrypt password hashing with a per-password salt (cost factor 12)
- Role-based access control enforced at the page and action level
- Upload validation by **file content**, not extension; size limits enforced
- Uploaded files are only ever decoded as images — never executed, and never
  written to a path derived from a user-supplied filename
- Parameterised queries throughout via the SQLAlchemy ORM
- Full audit trail of sign-ins, inspections, review decisions and report generation
- Secrets resolved from `st.secrets` or the environment; never committed to the
  repository
- Login failures do not reveal whether a username exists
            """
        )

    with right:
        st.markdown("**Not implemented — prototype limitations**")
        st.markdown(
            """
- No multi-factor authentication
- No account lockout, password rotation or complexity policy
- Session state is Streamlit's, not a signed server-side session store
- No encryption at rest for the SQLite database
- No rate limiting on sign-in attempts
- Demonstration credentials are published in the README
- No formal penetration test or independent security review
            """
        )
        c.note(
            "This is a hackathon prototype. Before any real enforcement use it would "
            "need an identity provider, an encrypted managed database, signed "
            "sessions, rate limiting and a security review."
        )

    st.divider()
    st.markdown("##### Legal scope and limitations")
    c.legal_note(
        "This system screens packaged commodity labels against the Legal Metrology "
        "(Packaged Commodities) Rules, 2011 and produces indicative findings only. "
        "It does not make legal determinations. Character heights estimated from "
        "photographs are not field-verified measurements and the readability "
        "indicator is not a statutory measurement of legibility. Several rules — "
        "particularly those concerning physical dimensions, placement on the "
        "principal display panel and printed colour contrast — cannot be reliably "
        "determined from an image and are deliberately referred for field "
        "verification. The Legal Metrology Act, 2009 and the Rules made under it, as "
        "published in the Gazette of India, prevail in case of any discrepancy."
    )

c.app_footer()
