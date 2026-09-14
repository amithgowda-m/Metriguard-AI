"""Authentication, role-based access control and the audit trail."""

from __future__ import annotations

import pytest

from metriguard.core.database import session_scope
from metriguard.core.enums import ROLE_PERMISSIONS, Role
from metriguard.core.repository import audit_df
from metriguard.core.security import (
    DEMO_ACCOUNTS, audit, authenticate, can, create_user, hash_password,
    new_reference, verify_password,
)


# --------------------------------------------------------------------------- #
# Password hashing
# --------------------------------------------------------------------------- #
def test_passwords_are_hashed_not_stored():
    digest = hash_password("correct horse battery staple")
    assert digest != "correct horse battery staple"
    assert digest.startswith("$2b$")
    assert verify_password("correct horse battery staple", digest)
    assert not verify_password("wrong password", digest)


def test_same_password_produces_different_hashes():
    """A per-password salt means identical passwords must not collide."""
    assert hash_password("same") != hash_password("same")


def test_verification_never_raises_on_malformed_input():
    assert verify_password("x", "not-a-bcrypt-hash") is False
    assert verify_password("", "") is False
    assert verify_password("x", "") is False


# --------------------------------------------------------------------------- #
# Authentication
# --------------------------------------------------------------------------- #
def test_seeded_demo_accounts_authenticate():
    with session_scope() as session:
        for account in DEMO_ACCOUNTS:
            user = authenticate(session, account["username"], account["password"])
            assert user is not None, f"{account['username']} should sign in"
            assert user.role == account["role"].value


def test_wrong_password_is_rejected():
    with session_scope() as session:
        assert authenticate(session, "admin", "not-the-password") is None


def test_unknown_user_is_rejected_indistinguishably():
    """Failure must not reveal whether the username exists."""
    with session_scope() as session:
        assert authenticate(session, "no-such-user", "whatever") is None
        assert authenticate(session, "admin", "whatever") is None


def test_last_login_is_recorded():
    with session_scope() as session:
        user = authenticate(session, "inspector", "inspect123")
        assert user.last_login_at is not None


def test_deactivated_accounts_cannot_sign_in():
    with session_scope() as session:
        user = create_user(
            session, username="suspended", password="secret123",
            full_name="Suspended User", role=Role.INSPECTOR,
        )
        user.is_active = False
        session.flush()

    with session_scope() as session:
        assert authenticate(session, "suspended", "secret123") is None


def test_duplicate_usernames_are_rejected():
    with session_scope() as session:
        with pytest.raises(ValueError, match="already exists"):
            create_user(
                session, username="admin", password="secret123",
                full_name="Impostor", role=Role.ADMIN,
            )


def test_weak_passwords_are_rejected():
    with session_scope() as session:
        with pytest.raises(ValueError, match="at least 6"):
            create_user(
                session, username="weakling", password="abc",
                full_name="Weak", role=Role.VIEWER,
            )


# --------------------------------------------------------------------------- #
# Role-based access control
# --------------------------------------------------------------------------- #
def test_admin_holds_every_permission():
    everything = {p for perms in ROLE_PERMISSIONS.values() for p in perms}
    assert ROLE_PERMISSIONS[Role.ADMIN] == everything


def test_viewer_is_read_only():
    viewer = ROLE_PERMISSIONS[Role.VIEWER]
    assert "inspection.view" in viewer
    for forbidden in (
        "inspection.create", "violation.review", "report.generate",
        "users.manage", "inspection.delete",
    ):
        assert forbidden not in viewer


def test_inspector_can_work_but_not_administer():
    assert can(Role.INSPECTOR, "inspection.create")
    assert can(Role.INSPECTOR, "violation.review")
    assert not can(Role.INSPECTOR, "users.manage")
    assert not can(Role.INSPECTOR, "inspection.delete")


def test_permission_check_is_safe_with_bad_input():
    assert can(None, "inspection.create") is False
    assert can("NOT_A_ROLE", "inspection.create") is False
    assert can(Role.ADMIN, "no.such.permission") is False


def test_role_strings_resolve():
    assert can("ADMIN", "users.manage") is True
    assert can("VIEWER", "users.manage") is False


# --------------------------------------------------------------------------- #
# Audit trail
# --------------------------------------------------------------------------- #
def test_audit_entries_are_recorded():
    with session_scope() as session:
        audit(
            session, action="TEST_ACTION", username="pytest",
            entity_type="test", entity_id=42, detail="audit trail check",
        )

    df = audit_df(limit=200)
    assert not df.empty
    assert "TEST_ACTION" in df["action"].values


def test_audit_never_breaks_the_operation_it_records():
    """A failing audit write must not propagate."""
    class Broken:
        def add(self, _):
            raise RuntimeError("database exploded")

        def flush(self):
            raise RuntimeError("database exploded")

    audit(Broken(), action="WILL_FAIL", username="pytest")  # must not raise


def test_audit_detail_is_truncated():
    with session_scope() as session:
        audit(session, action="LONG", username="pytest", detail="x" * 5000)

    df = audit_df(limit=50)
    row = df[df["action"] == "LONG"].iloc[0]
    assert len(row["detail"]) <= 2000


# --------------------------------------------------------------------------- #
# References
# --------------------------------------------------------------------------- #
def test_references_are_unique_and_prefixed():
    references = {new_reference("INS") for _ in range(300)}
    assert len(references) == 300
    assert all(r.startswith("INS-") for r in references)
