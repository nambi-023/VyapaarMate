"""Passwords, sessions, roles and business isolation."""

from __future__ import annotations

import pytest

from application.errors import Conflict, Forbidden, Unauthorized
from auth import passwords, permissions
from auth import service
from database import repositories

PASSWORD = "correct-horse"


def test_a_hash_is_salted_and_verifies():
    first = passwords.hash_password(PASSWORD)
    second = passwords.hash_password(PASSWORD)

    assert first != second
    assert PASSWORD not in first
    assert passwords.verify_password(PASSWORD, first)
    assert not passwords.verify_password("wrong-horse", first)
    assert not passwords.verify_password(PASSWORD, "not-a-hash")


def test_a_short_password_is_refused():
    with pytest.raises(passwords.PasswordError):
        passwords.hash_password("short")
    with pytest.raises(ValueError):
        passwords.validate_new_password("   ")


def test_owner_setup_signs_in_and_creates_the_membership(db):
    conn, business = db
    assert service.setup_required(conn)

    result = service.create_owner(
        conn, email="Owner@Local", password=PASSWORD, name="Owner"
    )

    assert result["user"]["email"] == "owner@local"
    assert result["business"]["business_id"] == business["id"]
    assert result["business"]["role"] == "owner"
    assert "orders.approve" in result["permissions"]
    assert not service.setup_required(conn)
    membership = repositories.membership_for(
        conn, int(result["user"]["id"]), business["id"]
    )
    assert membership["role"] == "owner"


def test_setup_runs_only_once(db):
    conn, _business = db
    service.create_owner(conn, email="owner@local", password=PASSWORD)

    with pytest.raises(Conflict) as error:
        service.create_owner(conn, email="second@local", password=PASSWORD)
    assert error.value.code == "setup_done"


def test_resolve_returns_the_session_context(db):
    conn, business = db
    result = service.create_owner(conn, email="owner@local", password=PASSWORD)

    session = service.resolve(conn, result["token"])

    assert session is not None
    assert session.ctx.business_id == business["id"]
    assert session.ctx.role == "owner"
    assert session.email == "owner@local"
    assert session.csrf_token == result["csrf_token"]


def test_wrong_password_and_unknown_email_look_the_same(db):
    conn, _business = db
    service.create_owner(conn, email="owner@local", password=PASSWORD)

    with pytest.raises(Unauthorized) as wrong:
        service.login(conn, email="owner@local", password="wrong-horse")
    with pytest.raises(Unauthorized) as unknown:
        service.login(conn, email="nobody@local", password=PASSWORD)

    assert wrong.value.message == unknown.value.message


def test_inactive_user_cannot_sign_in(db):
    conn, _business = db
    result = service.create_owner(conn, email="owner@local", password=PASSWORD)
    conn.execute(
        "UPDATE users SET is_active = 0 WHERE id = ?", (result["user"]["id"],)
    )
    conn.commit()

    with pytest.raises(Unauthorized):
        service.login(conn, email="owner@local", password=PASSWORD)


def test_an_expired_session_is_rejected(db):
    conn, _business = db
    result = service.create_owner(conn, email="owner@local", password=PASSWORD)
    conn.execute(
        "UPDATE sessions SET expires_at = '2000-01-01T00:00:00+00:00' "
        "WHERE token_hash = ?",
        (service.token_hash(result["token"]),),
    )
    conn.commit()

    assert service.resolve(conn, result["token"]) is None


def test_logout_revokes_the_session(db):
    conn, _business = db
    result = service.create_owner(conn, email="owner@local", password=PASSWORD)

    service.logout(conn, result["token"])

    assert service.resolve(conn, result["token"]) is None
    assert conn.execute(
        "SELECT revoked_at FROM sessions WHERE token_hash = ?",
        (service.token_hash(result["token"]),),
    ).fetchone()["revoked_at"]


def test_logout_all_revokes_every_session_of_the_user(db):
    conn, _business = db
    first = service.create_owner(conn, email="owner@local", password=PASSWORD)
    second = service.login(conn, email="owner@local", password=PASSWORD)

    count = service.logout_all(conn, int(first["user"]["id"]))

    assert count >= 2
    assert service.resolve(conn, first["token"]) is None
    assert service.resolve(conn, second["token"]) is None


def test_role_matrix_is_server_side_and_fails_closed():
    owner = permissions.permissions_for("owner")
    operator = permissions.permissions_for("operator")
    warehouse = permissions.permissions_for("warehouse")
    delivery = permissions.permissions_for("delivery")

    assert "settings.write" in owner
    assert "orders.approve" in owner
    assert "orders.approve" not in operator
    assert "orders.write" in operator
    assert "stock.write" in warehouse
    assert "customers.read" not in warehouse
    assert delivery == frozenset({"orders.read", "delivery.write"})
    with pytest.raises(permissions.UnknownRole):
        permissions.permissions_for("wizard")


def test_a_second_business_needs_its_own_membership(db):
    conn, business = db
    service.create_owner(conn, email="owner@local", password=PASSWORD)

    conn.execute("INSERT INTO businesses (name, type) VALUES ('Second shop', 'distributor')")
    second_id = int(
        conn.execute("SELECT id FROM businesses WHERE name = 'Second shop'").fetchone()["id"]
    )
    user_id = repositories.create_user(
        conn,
        business_id=second_id,
        name="Second Owner",
        role="owner",
        email="second@local",
        password_hash=passwords.hash_password("second-horse"),
    )
    repositories.ensure_membership(
        conn,
        user_id=user_id,
        business_id=second_id,
        role="owner",
        is_default=True,
    )
    conn.commit()

    # The demo owner cannot enter the second business.
    with pytest.raises(Forbidden):
        service.login(
            conn, email="owner@local", password=PASSWORD, business_id=second_id
        )

    # The second owner lands in their own business and nowhere else.
    result = service.login(conn, email="second@local", password="second-horse")
    assert result["business"]["business_id"] == second_id
    session = service.resolve(conn, result["token"])
    assert session.ctx.business_id == second_id
    assert len(result["memberships"]) == 1


def test_operator_permissions_come_from_the_membership(db):
    conn, business = db
    service.create_owner(conn, email="owner@local", password=PASSWORD)
    user_id = repositories.create_user(
        conn,
        business_id=business["id"],
        name="Operator",
        role="operator",
        email="operator@local",
        password_hash=passwords.hash_password("operator-horse"),
    )
    repositories.ensure_membership(
        conn, user_id=user_id, business_id=business["id"], role="operator"
    )
    conn.commit()

    result = service.login(conn, email="operator@local", password="operator-horse")

    assert "orders.write" in result["permissions"]
    assert "orders.approve" not in result["permissions"]
    assert "payments.write" not in result["permissions"]
