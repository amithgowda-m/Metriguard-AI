"""MetriGuard AI - Legal Metrology Compliance Inspector.

Streamlit entry point: configuration, authentication gate and navigation.

Run locally with::

    streamlit run app.py
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import streamlit as st

# Ensure the package is importable when Streamlit runs this file directly.
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from metriguard.core.config import (  # noqa: E402
    APP_NAME, APP_TAGLINE, APP_VERSION, RULESET_VERSION, get_settings,
)
from metriguard.ui import state  # noqa: E402
from metriguard.ui.theme import BRAND, inject_css  # noqa: E402

st.set_page_config(
    page_title=f"{APP_NAME} · {APP_TAGLINE}",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "About": (
            f"**{APP_NAME}** v{APP_VERSION}\n\n"
            "Automated compliance screening for packaged commodities under the "
            "Legal Metrology (Packaged Commodities) Rules, 2011.\n\n"
            "Findings are indicative and do not constitute a legal determination."
        )
    },
)

# RapidOCR logs model paths at INFO on every call; keep the server log readable.
logging.basicConfig(
    level=getattr(logging, get_settings().log_level, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logging.getLogger("RapidOCR").setLevel(logging.WARNING)


def preflight() -> bool:
    """Check native dependencies before anything imports them deeper in the stack.

    Without this, a missing system library surfaces as Streamlit's redacted
    "original error message has been hidden" page with the real cause buried in
    server logs. Catching it here turns an opaque failure into an instruction.
    """
    try:
        import cv2  # noqa: F401
    except ImportError as exc:
        message = str(exc)
        st.error("MetriGuard could not start: OpenCV failed to load.", icon="🚫")

        if "libGL" in message or "libgthread" in message or "libglib" in message:
            st.markdown(
                """
**Cause.** The installed OpenCV build needs system graphics libraries that this
container does not provide by default.

**Fix.** Ensure `packages.txt` exists in the repository root containing:

```text
libgl1
libglib2.0-0
```

one package per line, then reboot the app from **Manage app → Reboot**.

`rapidocr` depends on the full `opencv_python` build, so these libraries are
required even though the application itself never opens a GUI window.
                """
            )
        else:
            st.markdown(
                "Reinstall the pinned dependencies:\n\n"
                "```bash\npip uninstall -y opencv-python opencv-python-headless\n"
                "pip install -r requirements.txt\n```"
            )

        with st.expander("Technical detail"):
            st.code(message, language=None)
        return False
    return True


def render_login() -> None:
    """Full-page sign-in with the demo credentials published inline."""
    inject_css()

    left, right = st.columns([1.05, 0.95], gap="large")

    with left:
        st.markdown(
            f"""<div class="mg-masthead" style="padding:30px 32px">
                <h1 style="font-size:2rem !important">⚖️ {APP_NAME}</h1>
                <p style="font-size:1rem">{APP_TAGLINE}</p>
                <div class="mg-meta">
                    <span>Legal Metrology Act, 2009</span>
                    <span>LMPC Rules, 2011</span>
                    <span>Ruleset {RULESET_VERSION}</span>
                </div>
            </div>""",
            unsafe_allow_html=True,
        )
        st.markdown(
            """
**What this system does**

Uploads of packaged commodity images are analysed through a four-stage pipeline:

1. **Perception** — image preprocessing and OCR extract text with bounding boxes and confidence.
2. **Interpretation** — structured declarations are extracted (manufacturer, net quantity, MRP, dates, consumer care).
3. **Compliance** — a deterministic, versioned rule engine evaluates the applicable rules.
4. **Evidence** — every finding is traceable from the original photograph through to the rule it engages.

The AI reads the package. The rule engine checks it. **The inspector decides.**
            """
        )
        st.markdown(
            '<div class="mg-legal">This system produces indicative screening findings '
            "to support enforcement activity. It does not make legal determinations. "
            "The Legal Metrology Act, 2009 and the Rules made under it, as published in "
            "the Gazette of India, prevail in case of any discrepancy.</div>",
            unsafe_allow_html=True,
        )

    with right:
        st.markdown("### Sign in")
        with st.form("login_form", clear_on_submit=False):
            username = st.text_input("Username", placeholder="inspector")
            password = st.text_input("Password", type="password", placeholder="••••••••")
            submitted = st.form_submit_button(
                "Sign in", use_container_width=True, type="primary"
            )

        if submitted:
            ok, message = state.login(username.strip(), password)
            if ok:
                st.rerun()
            else:
                st.error(message, icon="🚫")

        st.markdown("#### Demonstration accounts")
        st.caption(
            "This deployment holds synthetic data only. Credentials are published "
            "so the demonstration can be explored freely."
        )
        st.dataframe(
            {
                "Username": ["admin", "senior", "inspector", "viewer"],
                "Password": ["admin123", "senior123", "inspect123", "viewer123"],
                "Role": [
                    "Administrator", "Senior Inspector", "Inspector", "Viewer (read-only)",
                ],
            },
            hide_index=True,
            use_container_width=True,
        )

        quick = st.columns(2)
        if quick[0].button("Sign in as Inspector", use_container_width=True):
            ok, _ = state.login("inspector", "inspect123")
            if ok:
                st.rerun()
        if quick[1].button("Sign in as Administrator", use_container_width=True):
            ok, _ = state.login("admin", "admin123")
            if ok:
                st.rerun()


def render_sidebar() -> None:
    user = state.current_user()
    settings = get_settings()

    with st.sidebar:
        st.markdown(
            f"""<div style="display:flex;align-items:center;gap:10px;margin-bottom:4px">
                <div style="font-size:1.55rem">⚖️</div>
                <div>
                    <div style="font-weight:750;font-size:1.02rem;color:{BRAND};
                                line-height:1.15">{APP_NAME}</div>
                    <div style="font-size:.7rem;color:#5B6068">{APP_TAGLINE}</div>
                </div>
            </div>""",
            unsafe_allow_html=True,
        )
        st.divider()

        if user:
            st.markdown(
                f"""<div style="font-size:.86rem;font-weight:650">{user['full_name']}</div>
                <div style="font-size:.74rem;color:#5B6068">{user['designation'] or '—'}</div>
                <div style="font-size:.74rem;color:#5B6068">
                    {user['role'].replace('_',' ').title()} · {user['jurisdiction'] or '—'}
                </div>""",
                unsafe_allow_html=True,
            )
            if st.button("Sign out", use_container_width=True):
                state.logout()
                st.rerun()

        st.divider()
        st.caption("System status")
        st.markdown(
            f"""<div style="font-size:.75rem;line-height:1.75;color:#5B6068">
            <div>OCR engine &nbsp;<b style="color:#2F6F4E">Ready</b></div>
            <div>Ruleset &nbsp;<b>{RULESET_VERSION}</b></div>
            <div>LLM assist &nbsp;<b style="color:{'#2F6F4E' if settings.llm_enabled else '#5B6068'}">
                {'Enabled (' + settings.model + ')' if settings.llm_enabled else 'Disabled'}</b></div>
            <div>Version &nbsp;<b>v{APP_VERSION}</b></div>
            </div>""",
            unsafe_allow_html=True,
        )
        if not settings.llm_enabled:
            st.caption(
                "The optional LLM assist is off. All detection, extraction and "
                "compliance checking run fully offline."
            )


def build_navigation():
    """Assemble the navigation, filtered by the signed-in user's permissions."""
    pages_dir = "metriguard/app_pages"

    inspection_pages = [
        st.Page(f"{pages_dir}/dashboard.py", title="Dashboard", icon="🏠", default=True),
        st.Page(f"{pages_dir}/inspection.py", title="New Inspection", icon="🔍"),
        st.Page(f"{pages_dir}/history.py", title="Inspection History", icon="📋"),
    ]
    casework_pages = [
        st.Page(f"{pages_dir}/violations.py", title="Violations", icon="🚨"),
        st.Page(f"{pages_dir}/products.py", title="Products", icon="📦"),
        st.Page(f"{pages_dir}/reports.py", title="Reports", icon="📄"),
    ]
    reference_pages = [
        st.Page(f"{pages_dir}/analytics.py", title="Analytics", icon="📊"),
        st.Page(f"{pages_dir}/rules.py", title="Rule Repository", icon="📜"),
        st.Page(f"{pages_dir}/settings.py", title="Settings", icon="⚙️"),
    ]

    return st.navigation(
        {
            "Inspection": inspection_pages,
            "Casework": casework_pages,
            "Reference": reference_pages,
        }
    )


def main() -> None:
    if not preflight():
        return

    state.bootstrap()

    if not state.is_authenticated():
        render_login()
        return

    inject_css()
    render_sidebar()
    build_navigation().run()


main()
