"""Authentication, role-based access control and audit logging.

Prototype vs production
-----------------------
This is hackathon-grade auth suitable for a demonstration deployment:
bcrypt password hashing, role gating and a full audit trail. It is explicitly
NOT production-grade - see ``docs/ARCHITECTURE.md`` for the gap list
(no MFA, no rotation/lockout policy, Streamlit session state rather than
signed server-side sessions).
"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timezone

import bcrypt
from sqlalchemy import select
from sqlalchemy.orm import Session

from .enums import ROLE_PERMISSIONS, Role
from .models import AuditLog, User

logger = logging.getLogger(__name__)

#: Seeded accounts for the demo deployment. Passwords are intentionally
#: published in the README - this instance holds only synthetic data.
DEMO_ACCOUNTS: list[dict] = [
    {
        "username": "admin",
        "password": "admin123",
        "full_name": "System Administrator",
        "email": "admin@metriguard.gov.in",
        "role": Role.ADMIN,
        "designation": "Controller of Legal Metrology",
        "jurisdiction": "National",
    },
    {
        "username": "senior",
        "password": "senior123",
        "full_name": "R. Krishnan",
        "email": "r.krishnan@metriguard.gov.in",
        "role": Role.SENIOR_INSPECTOR,
        "designation": "Senior Legal Metrology Officer",
        "jurisdiction": "Karnataka",
    },
    {
        "username": "inspector",
        "password": "inspect123",
        "full_name": "A. Sharma",
        "email": "a.sharma@metriguard.gov.in",
        "role": Role.INSPECTOR,
        "designation": "Legal Metrology Inspector",
        "jurisdiction": "Bengaluru Urban",
    },
    {
        "username": "viewer",
        "password": "viewer123",
        "full_name": "Audit Observer",
        "email": "audit@metriguard.gov.in",
        "role": Role.VIEWER,
        "designation": "Compliance Analyst",
        "jurisdiction": "National",
    },
]


# --------------------------------------------------------------------------- #
# Password hashing
# --------------------------------------------------------------------------- #
def hash_password(password: str) -> str:
    """Hash a password with bcrypt (per-password random salt)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time password verification. Never raises on malformed hashes."""
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------- #
# User provisioning
# --------------------------------------------------------------------------- #
def ensure_default_users(session: Session) -> None:
    """Create the seeded demo accounts if they do not already exist."""
    existing = {u.username for u in session.execute(select(User)).scalars()}
    created = 0
    for spec in DEMO_ACCOUNTS:
        if spec["username"] in existing:
            continue
        session.add(
            User(
                username=spec["username"],
                full_name=spec["full_name"],
                email=spec["email"],
                password_hash=hash_password(spec["password"]),
                role=spec["role"].value,
                designation=spec["designation"],
                jurisdiction=spec["jurisdiction"],
                is_active=True,
                is_demo=True,
            )
        )
        created += 1
    if created:
        session.flush()
        logger.info("Seeded %d demo user account(s).", created)


def authenticate(session: Session, username: str, password: str) -> User | None:
    """Validate credentials and stamp ``last_login_at``.

    Returns None for unknown users, wrong passwords and deactivated accounts
    alike, so the caller cannot distinguish them (avoids user enumeration).
    """
    user = session.execute(
        select(User).where(User.username == username.strip().lower())
    ).scalar_one_or_none()

    if user is None or not user.is_active:
        # Burn a comparable amount of time so timing does not leak existence.
        verify_password(password, hash_password("dummy"))
        return None

    if not verify_password(password, user.password_hash):
        return None

    user.last_login_at = datetime.now(timezone.utc)
    session.flush()
    return user


def create_user(
    session: Session,
    *,
    username: str,
    password: str,
    full_name: str,
    role: Role,
    email: str = "",
    designation: str = "",
    jurisdiction: str = "",
) -> User:
    """Create a new account. Raises ValueError if the username is taken."""
    username = username.strip().lower()
    if not username or not password:
        raise ValueError("Username and password are required.")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")

    clash = session.execute(select(User).where(User.username == username)).scalar_one_or_none()
    if clash is not None:
        raise ValueError(f"Username '{username}' already exists.")

    user = User(
        username=username,
        full_name=full_name.strip() or username,
        email=email.strip(),
        password_hash=hash_password(password),
        role=role.value,
        designation=designation.strip(),
        jurisdiction=jurisdiction.strip(),
    )
    session.add(user)
    session.flush()
    return user


# --------------------------------------------------------------------------- #
# Authorisation
# --------------------------------------------------------------------------- #
def can(role: Role | str | None, permission: str) -> bool:
    """Return True when ``role`` grants ``permission``."""
    if role is None:
        return False
    if isinstance(role, str):
        try:
            role = Role(role)
        except ValueError:
            return False
    return permission in ROLE_PERMISSIONS.get(role, set())


# --------------------------------------------------------------------------- #
# Audit trail
# --------------------------------------------------------------------------- #
def audit(
    session: Session,
    *,
    action: str,
    username: str = "",
    user_id: int | None = None,
    entity_type: str = "",
    entity_id: str | int = "",
    detail: str = "",
) -> None:
    """Append an audit record.

    Auditing must never break the operation it records, so failures here are
    logged and swallowed rather than propagated.
    """
    try:
        session.add(
            AuditLog(
                user_id=user_id,
                username=username,
                action=action,
                entity_type=entity_type,
                entity_id=str(entity_id),
                detail=detail[:2000],
            )
        )
        session.flush()
    except Exception:  # pragma: no cover - defensive
        logger.exception("Failed to write audit log for action=%s", action)


def new_reference(prefix: str) -> str:
    """Generate a human-quotable reference such as ``INS-20260912-7F3A2B``."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"{prefix}-{stamp}-{secrets.token_hex(3).upper()}"
