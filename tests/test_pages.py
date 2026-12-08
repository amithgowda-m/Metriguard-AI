"""Streamlit page smoke tests.

Streamlit executes page files as top-level scripts rather than package modules,
so these tests catch import-time and render-time failures that a plain
``import`` check cannot - including the relative-import trap that silently
breaks every page under ``st.navigation``.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

#: AppTest resolves relative paths against the *calling* file, so anchor on the
#: repository root rather than the tests directory.
ROOT = Path(__file__).resolve().parents[1]

PAGES = [
    "dashboard", "inspection", "history", "violations",
    "products", "reports", "analytics", "rules", "settings",
    "risk", "benchmark",
]

ADMIN = {
    "id": 1, "username": "admin", "full_name": "System Administrator",
    "role": "ADMIN", "designation": "Controller of Legal Metrology",
    "jurisdiction": "National", "email": "admin@example.gov.in",
}
VIEWER = {
    "id": 4, "username": "viewer", "full_name": "Audit Observer",
    "role": "VIEWER", "designation": "Compliance Analyst",
    "jurisdiction": "National", "email": "viewer@example.gov.in",
}


def _run(page: str, user: dict) -> AppTest:
    at = AppTest.from_file(
        str(ROOT / "metriguard" / "app_pages" / f"{page}.py"), default_timeout=240
    )
    at.session_state["mg_user"] = user
    at.run()
    return at


@pytest.mark.parametrize("page", PAGES)
def test_page_renders_without_error(page):
    at = _run(page, ADMIN)
    assert not at.exception, [str(e.value) for e in at.exception]
    assert not at.error, [e.value for e in at.error]


@pytest.mark.parametrize("page", PAGES)
def test_page_uses_absolute_imports(page):
    """Regression: `from ..x import y` raises under st.navigation's exec()."""
    source = (ROOT / "metriguard" / "app_pages" / f"{page}.py").read_text(encoding="utf-8")
    for line in source.splitlines():
        stripped = line.strip()
        assert not stripped.startswith("from .."), (
            f"{page}.py uses a relative import, which fails when Streamlit "
            f"executes the page as a script: {stripped}"
        )


def test_app_entrypoint_renders_the_login_gate():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=240)
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    # Unauthenticated users get the sign-in form, not the navigation.
    assert len(at.text_input) >= 2


def test_unauthenticated_pages_do_not_leak_actions():
    """A viewer must not be offered inspection or review controls."""
    at = _run("inspection", VIEWER)
    assert not at.exception
    assert any("does not include" in w.value for w in at.warning)


def test_viewer_cannot_generate_reports():
    at = _run("reports", VIEWER)
    assert not at.exception
    assert any("does not include" in w.value for w in at.warning)


def test_dashboard_reports_real_counts():
    """Dashboard figures must come from the database, never be hard-coded."""
    from metriguard.core.repository import dashboard_summary

    summary = dashboard_summary()
    at = _run("dashboard", ADMIN)
    assert not at.exception

    if summary["total"] == 0:
        assert any("No inspections" in m.value for m in at.markdown)
    else:
        rendered = " ".join(m.value for m in at.markdown)
        assert str(summary["total"]) in rendered
