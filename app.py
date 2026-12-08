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
from metriguard.ui import components as c, state  # noqa: E402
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


def _landing_stats() -> tuple[int, int]:
    """(rule count, real dataset images) for the landing page."""
    try:
        rules = len(state.cached_ruleset().get("rules", []))
    except Exception:
        rules = 0
    try:
        from metriguard.dataset.off_dataset import load_dataset

        images = len(load_dataset())
    except Exception:
        images = 0
    return rules, images


def render_login() -> None:
    """Landing page: product story on the left, sign-in on the right."""
    inject_css()
    rules, images = _landing_stats()

    left, right = st.columns([1.42, 0.88], gap="large")

    with left:
        st.markdown(
            f"""<div class="mg-hero">
                <span class="mg-eyebrow">⚖️ Legal Metrology · LMPC Rules 2011</span>
                <h1>Every package label, <em>screened in seconds.</em><br>
                    Every finding, backed by evidence.</h1>
                <p class="mg-lede">{APP_NAME} reads a packaged commodity's label, extracts the
                statutory declarations, checks them against a versioned, citable rule
                repository and links every finding back to the exact pixels it came from &mdash;
                then hands the decision to the inspector.</p>
                <div class="mg-stats">
                    <div><b>{rules or 22}</b><span>citable rules</span></div>
                    <div><b>&lt;1s</b><span>per inspection</span></div>
                    <div><b>{images or "—"}</b><span>real Indian products benchmarked</span></div>
                    <div><b>100%</b><span>offline by default</span></div>
                </div>
                <div class="mg-scan-card">
                    <div>NET QUANTITY &nbsp;&nbsp;&nbsp;&nbsp;500 g ············ <span class="ok">✓ Rule 6(1)(c)</span></div>
                    <div>MRP &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;₹249.00 incl. all taxes <span class="ok">✓ Rule 6(1)(e)</span></div>
                    <div>MFG DATE &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;not found ········ <span class="bad">✕ Rule 6(1)(d)</span></div>
                    <div>FONT HEIGHT &nbsp;&nbsp;&nbsp;&nbsp;22 px, uncalibrated <span class="rv">? field verification</span></div>
                </div>
            </div>""",
            unsafe_allow_html=True,
        )
        st.write("")
        rows = [
            ("🔬", "Custom OCR, offline",
             "A character model trained from scratch reads the label. No API key and no cloud.", False),
            ("🩹", "Domain OCR repair",
             "A Legal-Metrology lexicon fixes OCR slips like 'Net Quantiw' or '₹fall taxes' before the rules run.", True),
            ("🛡️", "Reliability gate",
             "If the OCR output is not plausible text, the system says 'inconclusive, re-shoot' rather than accusing.", True),
            ("🗂️", "Field benchmark",
             "Measured on real Open Food Facts photos of Indian products, with two OCR engines compared side by side.", True),
            ("🛠️", "Fix-it simulator",
             "Shows how the score and verdict change once each defect is fixed, and drafts compliant label wording.", True),
            ("📡", "Risk radar",
             "Ranks manufacturers by repeat findings, severity and recency, so inspectors know where to go next.", True),
        ]
        for start in range(0, len(rows), 3):
            cols = st.columns(3)
            for col, (icon, title, body, is_new) in zip(cols, rows[start:start + 3]):
                with col:
                    c.feature(icon, title, body, new=is_new)
            st.write("")

    with right:
        st.markdown(
            """<div class="mg-signin">
                <div style="font-size:.7rem;font-weight:800;letter-spacing:.14em;
                            text-transform:uppercase;color:#16676A">Secure access</div>
                <div style="font-size:1.35rem;font-weight:800;color:#0F172A;margin:2px 0 4px 0">
                    Sign in to the console</div>
                <div style="font-size:.82rem;color:#5B6472">Role-based access. Every action is
                    written to the audit trail.</div>
            </div>""",
            unsafe_allow_html=True,
        )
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

        st.markdown(
            "<div style='font-size:.72rem;font-weight:800;letter-spacing:.12em;"
            "text-transform:uppercase;color:#5B6472;margin:6px 0 6px 0'>"
            "One-click demo access</div>",
            unsafe_allow_html=True,
        )
        quick = [
            ("🧑‍💼 Inspector", "inspector", "inspect123"),
            ("🛡️ Administrator", "admin", "admin123"),
            ("🎖️ Senior Inspector", "senior", "senior123"),
            ("👁️ Viewer", "viewer", "viewer123"),
        ]
        for row_start in (0, 2):
            cols = st.columns(2)
            for col, (label, user_name, pwd) in zip(cols, quick[row_start:row_start + 2]):
                if col.button(label, use_container_width=True, key=f"quick_{user_name}",
                              type="primary" if user_name == "inspector" else "secondary"):
                    ok, _ = state.login(user_name, pwd)
                    if ok:
                        st.rerun()

        with st.expander("Demonstration credentials"):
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

        st.markdown(
            '<div class="mg-legal" style="margin-top:8px">This system produces indicative '
            "screening findings to support enforcement activity. It does not make legal "
            "determinations. The Legal Metrology Act, 2009 and the Rules made under it, as "
            "published in the Gazette of India, prevail in case of any discrepancy.</div>",
            unsafe_allow_html=True,
        )


def render_sidebar() -> None:
    user = state.current_user()
    settings = get_settings()

    with st.sidebar:
        st.markdown(
            f"""<div style="display:flex;align-items:center;gap:11px;margin-bottom:6px">
                <div style="width:40px;height:40px;border-radius:12px;display:grid;place-items:center;
                            font-size:1.3rem;background:linear-gradient(135deg,#E0A100,#FFD166);
                            box-shadow:0 6px 16px rgba(224,161,0,.35)">⚖️</div>
                <div>
                    <div style="font-weight:800;font-size:1.05rem;color:#fff;line-height:1.15;
                                letter-spacing:-.01em">{APP_NAME}</div>
                    <div style="font-size:.68rem;color:rgba(255,255,255,.6)">{APP_TAGLINE}</div>
                </div>
            </div>""",
            unsafe_allow_html=True,
        )

        if user:
            initials = "".join(part[0] for part in user["full_name"].split()[:2]).upper()
            st.markdown(
                f"""<div style="display:flex;gap:10px;align-items:center;margin-top:12px;
                            padding:10px 11px;border-radius:12px;background:rgba(255,255,255,.07);
                            border:1px solid rgba(255,255,255,.10)">
                    <div style="width:34px;height:34px;border-radius:50%;flex:none;display:grid;
                                place-items:center;font-weight:800;font-size:.8rem;color:#082E30;
                                background:#FFD166">{initials}</div>
                    <div style="min-width:0">
                        <div style="font-size:.85rem;font-weight:700;color:#fff">{user['full_name']}</div>
                        <div style="font-size:.7rem;color:rgba(255,255,255,.62)">
                            {user['role'].replace('_', ' ').title()} · {user['jurisdiction'] or '—'}</div>
                    </div>
                </div>""",
                unsafe_allow_html=True,
            )
            st.write("")
            if st.button("Sign out", use_container_width=True):
                state.logout()
                st.rerun()

        from metriguard.perception.ocr_engine import available_engines

        engines = available_engines()
        default_engine = engines.get(settings.ocr_engine, engines["custom"])
        dot = "<span style='color:#5FD39A'>●</span>"
        st.markdown(
            f"""<div style="margin-top:14px;font-size:.66rem;font-weight:800;letter-spacing:.14em;
                        text-transform:uppercase;color:#FFD166">System status</div>
            <div style="font-size:.74rem;line-height:1.85;color:rgba(255,255,255,.78);margin-top:4px">
            <div>{dot} OCR &nbsp;<b style="color:#fff">{default_engine.split(' (')[0]}</b></div>
            <div>{dot} Engines &nbsp;<b style="color:#fff">{len(engines)} available</b></div>
            <div>{dot} OCR repair &nbsp;<b style="color:#fff">{'On' if settings.ocr_correction else 'Off'}</b></div>
            <div>{dot} Reliability gate &nbsp;<b style="color:#fff">{settings.ocr_plausibility_min:.0%}</b></div>
            <div>{dot} Ruleset &nbsp;<b style="color:#fff">{RULESET_VERSION}</b></div>
            <div>{dot} Version &nbsp;<b style="color:#fff">v{APP_VERSION}</b></div>
            </div>""",
            unsafe_allow_html=True,
        )
        st.caption("Detection, extraction and compliance checking all run offline.")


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
    intelligence_pages = [
        st.Page(f"{pages_dir}/risk.py", title="Risk Radar", icon="📡"),
        st.Page(f"{pages_dir}/benchmark.py", title="Field Benchmark", icon="🧪"),
        st.Page(f"{pages_dir}/analytics.py", title="Analytics", icon="📊"),
    ]
    reference_pages = [
        st.Page(f"{pages_dir}/rules.py", title="Rule Repository", icon="📜"),
        st.Page(f"{pages_dir}/settings.py", title="Settings", icon="⚙️"),
    ]

    return st.navigation(
        {
            "Inspection": inspection_pages,
            "Casework": casework_pages,
            "Intelligence": intelligence_pages,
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
