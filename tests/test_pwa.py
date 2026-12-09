"""M5 shell tests: public static app, auth status, manifest and cache rules.

These tests prove the shell is served and that the API is never cached. They do
not run the browser client; that is the live walkthrough in docs/PWA.md.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.deps import get_conn
from api.main import app
from helpers import install_stub

PASSWORD = "correct-horse"
WEB = Path(__file__).resolve().parent.parent / "web"


@pytest.fixture
def anon_client(db):
    conn, _business = db
    app.dependency_overrides[get_conn] = lambda: conn
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def client(db):
    conn, _business = db
    app.dependency_overrides[get_conn] = lambda: conn
    with TestClient(app) as test_client:
        setup = test_client.post(
            "/api/v1/auth/setup",
            json={"name": "Owner", "email": "owner@local", "password": PASSWORD},
        )
        assert setup.status_code == 201
        test_client.headers["X-CSRF-Token"] = setup.json()["csrf_token"]
        yield test_client
    app.dependency_overrides.clear()


def test_app_shell_is_public_and_not_cached(anon_client):
    response = anon_client.get("/app/")

    assert response.status_code == 200
    assert "VyapaarMate" in response.text
    assert response.headers["cache-control"] == "no-cache"


def test_root_sends_the_browser_to_the_app(anon_client):
    response = anon_client.get("/", follow_redirects=False)

    assert response.status_code in {302, 307}
    assert response.headers["location"] == "/app/"


def test_service_worker_is_served_fresh(anon_client):
    response = anon_client.get("/app/sw.js")

    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]
    assert response.headers["cache-control"] == "no-cache"
    assert "vm-shell" in response.text


def test_manifest_names_installable_icons(anon_client):
    response = anon_client.get("/app/manifest.webmanifest")

    assert response.status_code == 200
    body = json.loads(response.text)
    assert body["start_url"] == "./"
    assert body["display"] == "standalone"
    sizes = {icon["sizes"] for icon in body["icons"]}
    assert {"192x192", "512x512"} <= sizes
    assert any(icon.get("purpose") == "maskable" for icon in body["icons"])


def test_api_responses_stay_uncached(anon_client):
    response = anon_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"


def test_shell_files_exist():
    for name in (
        "index.html",
        "app.css",
        "app.js",
        "sw.js",
        "manifest.webmanifest",
        "icon-192.png",
        "icon-512.png",
        "icon-maskable-512.png",
    ):
        assert (WEB / name).is_file(), name
        assert (WEB / name).stat().st_size > 0


def test_auth_status_is_public_and_reports_setup(anon_client):
    response = anon_client.get("/api/v1/auth/status")

    assert response.status_code == 200
    body = response.json()
    assert body == {"setup_required": True, "authenticated": False}


def test_auth_status_is_public_after_setup(client):
    response = client.get("/api/v1/auth/status")

    assert response.status_code == 200
    body = response.json()
    assert body["setup_required"] is False
    assert body["authenticated"] is True


def test_auth_status_without_cookie_after_setup(client):
    client.cookies.clear()
    response = client.get("/api/v1/auth/status")

    assert response.status_code == 200
    assert response.json()["setup_required"] is False
    assert response.json()["authenticated"] is False


def test_products_carry_reorder_levels(client):
    response = client.get("/api/v1/products")

    assert response.status_code == 200
    rows = {row["sku"]: row for row in response.json()}
    assert rows["P008"]["reorder_level"] == 12
    assert rows["P010"]["reorder_level"] == 10
    assert rows["P008"]["stock_qty"] >= 0


def test_sales_read_is_authenticated(client):
    response = client.get("/api/v1/reports/sales")

    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_sales_read_needs_a_session(anon_client):
    response = anon_client.get("/api/v1/reports/sales")

    assert response.status_code == 401


def test_capabilities_do_not_claim_a_read_only_server(client):
    body = client.get("/api/v1/capabilities").json()

    assert body["read_only"] is False


def test_order_list_keeps_the_customer_name(client, monkeypatch):
    install_stub(monkeypatch)
    created = client.post(
        "/api/v1/orders",
        json={"text": "20 packet Parle-G", "customer_key": "C001", "assumed_quantity": 1},
        headers={"Idempotency-Key": "pwa-list-0001"},
    )
    assert created.status_code == 201
    order_id = created.json()["id"]

    listed = client.get("/api/v1/orders").json()
    row = next(order for order in listed if order["id"] == order_id)

    assert row["customer"] is not None
    assert row["customer"]["key"] == "C001"


def test_variable_font_is_served_with_a_font_type(anon_client):
    # Windows registry entries can make StaticFiles answer text/plain, which
    # blocks @font-face. api.main adds the type explicitly.
    response = anon_client.get("/app/fonts/InterVariable.woff2")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("font/woff2")
