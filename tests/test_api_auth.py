"""API authentication: setup, login, cookie, CSRF, expiry and tenancy."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.deps import get_conn
from api.main import app
from auth import passwords
from database import repositories

PASSWORD = "correct-horse"


@pytest.fixture
def anon_client(db):
    conn, _business = db
    app.dependency_overrides[get_conn] = lambda: conn
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _setup(client, password: str = PASSWORD) -> dict:
    response = client.post(
        "/api/v1/auth/setup",
        json={"name": "Owner", "email": "owner@local", "password": password},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_setup_creates_the_owner_and_signs_in(anon_client):
    response = anon_client.post(
        "/api/v1/auth/setup",
        json={"name": "Owner", "email": "Owner@Local", "password": PASSWORD},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "owner@local"
    assert body["business"]["role"] == "owner"
    assert "orders.approve" in body["permissions"]
    assert body["csrf_token"]
    assert anon_client.cookies.get("vm_session")


def test_setup_cannot_run_twice(anon_client):
    _setup(anon_client)

    response = anon_client.post(
        "/api/v1/auth/setup",
        json={"name": "Someone", "email": "other@local", "password": PASSWORD},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "setup_done"


def test_login_accepts_the_right_password_and_rejects_the_rest(anon_client):
    _setup(anon_client)
    anon_client.cookies.clear()

    good = anon_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@local", "password": PASSWORD},
    )
    wrong = anon_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@local", "password": "wrong-horse"},
    )
    unknown = anon_client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@local", "password": PASSWORD},
    )

    assert good.status_code == 200
    assert wrong.status_code == unknown.status_code == 401
    assert (
        wrong.json()["error"]["message"] == unknown.json()["error"]["message"]
    )


def test_me_lists_the_membership_and_csrf(anon_client):
    setup = _setup(anon_client)

    response = anon_client.get("/api/v1/me")

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "owner@local"
    assert body["business"]["role"] == "owner"
    assert body["csrf_token"] == setup["csrf_token"]
    assert len(body["memberships"]) == 1


def test_logout_needs_csrf_and_revokes_the_session(anon_client):
    setup = _setup(anon_client)

    without = anon_client.post("/api/v1/auth/logout")
    assert without.status_code == 403
    assert without.json()["error"]["code"] == "csrf_failed"

    with_token = anon_client.post(
        "/api/v1/auth/logout", headers={"X-CSRF-Token": setup["csrf_token"]}
    )
    assert with_token.status_code == 204

    after = anon_client.get("/api/v1/me")
    assert after.status_code == 401


def test_an_expired_session_is_rejected(anon_client, db):
    conn, _business = db
    _setup(anon_client)
    conn.execute(
        "UPDATE sessions SET expires_at = '2000-01-01T00:00:00+00:00'"
    )
    conn.commit()

    response = anon_client.get("/api/v1/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_signed_in"


def test_a_business_without_membership_is_forbidden(anon_client, db):
    conn, _business = db
    _setup(anon_client)
    conn.execute(
        "INSERT INTO businesses (name, type) VALUES ('Second shop', 'distributor')"
    )
    second_id = int(
        conn.execute(
            "SELECT id FROM businesses WHERE name = 'Second shop'"
        ).fetchone()["id"]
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
        conn, user_id=user_id, business_id=second_id, role="owner", is_default=True
    )
    conn.commit()
    anon_client.cookies.clear()

    response = anon_client.post(
        "/api/v1/auth/login",
        json={
            "email": "second@local",
            "password": "second-horse",
            "business_id": 1,
        },
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "wrong_business"


def test_a_business_id_in_the_query_is_ignored(anon_client, db):
    conn, business = db
    _setup(anon_client)
    repositories.create_order(
        conn,
        business_id=business["id"],
        customer_id=None,
        raw_message="demo order",
        language="en",
        lines=[],
        status="AWAITING_APPROVAL",
        total_minor=None,
    )
    conn.commit()

    conn.execute(
        "INSERT INTO businesses (name, type) VALUES ('Second shop', 'distributor')"
    )
    second_id = int(
        conn.execute(
            "SELECT id FROM businesses WHERE name = 'Second shop'"
        ).fetchone()["id"]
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
        conn, user_id=user_id, business_id=second_id, role="owner", is_default=True
    )
    conn.commit()
    anon_client.cookies.clear()
    login = anon_client.post(
        "/api/v1/auth/login",
        json={"email": "second@local", "password": "second-horse"},
    )
    assert login.status_code == 200

    response = anon_client.get(f"/api/v1/orders?business_id={business['id']}")

    assert response.status_code == 200
    assert response.json() == []
