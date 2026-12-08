"""Streamlit session state, cached resources and access helpers."""

from __future__ import annotations

import logging

import streamlit as st

from ..core.config import get_settings
from ..core.database import init_db, session_scope
from ..core.enums import Role
from ..core.security import audit, authenticate, can

logger = logging.getLogger(__name__)

SESSION_USER = "mg_user"
SESSION_RESULT = "mg_active_result"
SESSION_INSPECTION_ID = "mg_active_inspection_id"
SESSION_VIOLATION_ID = "mg_focus_violation_id"


@st.cache_resource(show_spinner=False)
def _engine(name: str):
    from ..perception.ocr_engine import build_engine

    return build_engine(name)


def get_ocr_engine(name: str | None = None):
    """Build each OCR engine once per server process.

    ``cache_resource`` is essential here: model weights are loaded once and
    reloading them on every rerun would make the app unusable. ``name`` is an
    engine key ("custom" / "rapidocr"); default is the ``OCR_ENGINE`` setting.
    """
    return _engine((name or get_settings().ocr_engine or "custom").lower())


@st.cache_resource(show_spinner=False)
def bootstrap() -> bool:
    """Initialise the database exactly once per server process."""
    init_db()
    return True


@st.cache_data(show_spinner=False)
def cached_ruleset() -> dict:
    """The versioned legal ruleset - static for the process lifetime."""
    from ..compliance.engine import load_ruleset

    return load_ruleset()


# --------------------------------------------------------------------------- #
# Authentication
# --------------------------------------------------------------------------- #
def current_user() -> dict | None:
    return st.session_state.get(SESSION_USER)


def is_authenticated() -> bool:
    return current_user() is not None


def current_role() -> Role | None:
    user = current_user()
    if not user:
        return None
    try:
        return Role(user["role"])
    except (KeyError, ValueError):
        return None


def has_permission(permission: str) -> bool:
    return can(current_role(), permission)


def login(username: str, password: str) -> tuple[bool, str]:
    """Attempt a login. Returns (success, message)."""
    if not username or not password:
        return False, "Enter both a username and a password."

    with session_scope() as session:
        user = authenticate(session, username, password)
        if user is None:
            audit(
                session, action="LOGIN_FAILED", username=username,
                entity_type="user", detail="Invalid credentials",
            )
            return False, "Invalid username or password."

        st.session_state[SESSION_USER] = {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
            "designation": user.designation,
            "jurisdiction": user.jurisdiction,
            "email": user.email,
        }
        audit(
            session, action="LOGIN", username=user.username, user_id=user.id,
            entity_type="user", entity_id=user.id, detail=f"Role {user.role}",
        )
    return True, f"Signed in as {st.session_state[SESSION_USER]['full_name']}."


def logout() -> None:
    user = current_user()
    if user:
        with session_scope() as session:
            audit(
                session, action="LOGOUT", username=user["username"],
                user_id=user["id"], entity_type="user", entity_id=user["id"],
            )
    for key in (SESSION_USER, SESSION_RESULT, SESSION_INSPECTION_ID, SESSION_VIOLATION_ID):
        st.session_state.pop(key, None)


def require_permission(permission: str, message: str = "") -> bool:
    """Render an access-denied notice and return False when not permitted."""
    if has_permission(permission):
        return True
    role = current_role()
    st.warning(
        message
        or (
            f"Your role ({role.label if role else 'unknown'}) does not include the "
            f"'{permission}' permission. Contact an administrator if you need access."
        ),
        icon="🔒",
    )
    return False


# --------------------------------------------------------------------------- #
# Active inspection helpers
# --------------------------------------------------------------------------- #
def set_active_result(outcome) -> None:
    st.session_state[SESSION_RESULT] = outcome


def active_result():
    return st.session_state.get(SESSION_RESULT)


def set_active_inspection(inspection_id: int) -> None:
    st.session_state[SESSION_INSPECTION_ID] = inspection_id


def active_inspection_id() -> int | None:
    return st.session_state.get(SESSION_INSPECTION_ID)


def focus_violation(violation_id: int | None) -> None:
    st.session_state[SESSION_VIOLATION_ID] = violation_id


def focused_violation_id() -> int | None:
    return st.session_state.get(SESSION_VIOLATION_ID)


def llm_available() -> bool:
    return get_settings().llm_enabled
