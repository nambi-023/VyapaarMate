"""API v1 contract tests: read-only, business-scoped, one error shape, trace ids."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from api.deps import get_conn
from api.main import app
from application import orders as order_use_cases
from application.context import system_context
from core.approval import commit
from auth import limits as login_limits
from helpers import install_stub

TRACE = re.compile(r"^[0-9a-f]{16}$")


@pytest.fixture
def stub(monkeypatch):
    return install_stub(monkeypatch)


PASSWORD = "correct-horse"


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


def test_login_is_throttled_after_five_wrong_passwords(client):
    login_limits.reset()
    try:
        for _ in range(5):
            wrong = client.post(
                "/api/v1/auth/login",
                json={"email": "owner@local", "password": "not-the-password"},
            )
            assert wrong.status_code == 401
        blocked = client.post(
            "/api/v1/auth/login",
            json={"email": "owner@local", "password": PASSWORD},
        )
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "too_many_attempts"
        assert blocked.json()["error"]["details"]["retry_after"] > 0
    finally:
        login_limits.reset()


def test_health_is_public(anon_client):
    response = anon_client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["mode"] == "authenticated"
    # The backend is reported honestly; the same suite runs on both engines.
    assert body["database"] in {"sqlite", "postgres"}
    assert TRACE.fullmatch(response.headers["X-Trace-ID"])


def test_business_reads_require_login(anon_client):
    response = anon_client.get("/api/v1/products")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_signed_in"


def test_products_are_paise_integers(client):
    response = client.get("/api/v1/products")

    assert response.status_code == 200
    products = response.json()
    assert len(products) == 10
    parle = next(row for row in products if row["sku"] == "P007")
    assert parle["price_paise"] == 2_500
    assert all(isinstance(row["price_paise"], int) for row in products)
    assert all(isinstance(row["stock_qty"], int) for row in products)


def test_unknown_product_has_the_standard_error_shape(client):
    response = client.get("/api/v1/products/P999")

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["details"] == {"sku": "P999"}
    assert error["trace_id"] == response.headers["X-Trace-ID"]


def test_orders_can_be_filtered_by_status(client, db, stub):
    conn, business = db
    prepared = order_use_cases.prepare_order_for(
        conn, system_context(business), "2 packet parle-g"
    )

    response = client.get("/api/v1/orders?status=AWAITING_APPROVAL")

    assert response.status_code == 200
    rows = response.json()
    assert [row["id"] for row in rows] == [prepared["db_order_id"]]
    assert rows[0]["status"] == "AWAITING_APPROVAL"


def test_order_detail_names_the_sku(client, db, stub):
    conn, business = db
    prepared = order_use_cases.prepare_order_for(
        conn, system_context(business), "2 packet parle-g"
    )

    response = client.get(f"/api/v1/orders/{prepared['db_order_id']}")

    assert response.status_code == 200
    order = response.json()
    assert order["items"][0]["product_id"] == "P007"
    assert order["total_paise"] == 5_000


def test_customers_keep_integer_paise_and_available_credit(client):
    response = client.get("/api/v1/customers")

    assert response.status_code == 200
    rows = {row["key"]: row for row in response.json()}
    assert rows["C002"]["available_credit_paise"] == 20_000
    assert rows["C002"]["unpaid_paise"] == 280_000


def test_report_summary_matches_the_database(client, db, stub):
    conn, business = db
    prepared = order_use_cases.prepare_order_for(
        conn, system_context(business), "2 packet parle-g"
    )
    commit(conn, prepared["db_order_id"], idempotency_key="api-report")

    response = client.get("/api/v1/reports/summary")

    assert response.status_code == 200
    summary = response.json()
    assert summary["completed_orders"] == 1
    assert summary["revenue_paise"] == 5_000
    assert summary["units_sold"] == 2


def test_sales_csv_is_an_attachment_with_rupee_columns(client, db, stub):
    conn, business = db
    prepared = order_use_cases.prepare_order_for(
        conn, system_context(business), "2 packet parle-g"
    )
    commit(conn, prepared["db_order_id"], idempotency_key="api-csv")

    response = client.get("/api/v1/reports/sales.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    first, second = response.text.strip().splitlines()[:2]
    assert first == "sku,product,units,revenue_rupees"
    assert second.startswith("P007,")
    assert second.endswith(",2,50.0")


def test_validation_error_uses_the_error_shape(client):
    response = client.get("/api/v1/stock/movements?limit=0")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert error["details"]["fields"]


def test_unknown_route_is_not_a_plain_fastapi_404(client):
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_unplanned_write_methods_are_not_exposed(client):
    response = client.put("/api/v1/orders", json={"text": "2 packet parle-g"})

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


PLANNED_WRITES = {
    ("/api/v1/auth/setup", "post"),
    ("/api/v1/auth/login", "post"),
    ("/api/v1/auth/logout", "post"),
    ("/api/v1/orders", "post"),
    ("/api/v1/orders/{order_id}/approve", "post"),
    ("/api/v1/orders/{order_id}/reject", "post"),
    ("/api/v1/orders/{order_id}/cancel", "post"),
    ("/api/v1/customers/{key}/payments", "post"),
    ("/api/v1/stock/movements", "post"),
    ("/api/v1/orders/{order_id}/deliveries", "post"),
    ("/api/v1/deliveries/{delivery_id}/status", "post"),
    ("/api/v1/orders/{order_id}/returns", "post"),
}


def test_openapi_exposes_only_the_planned_writes(client):
    schema = client.get("/openapi.json").json()

    for path, operations in schema["paths"].items():
        for method in operations:
            if method == "parameters":
                continue
            assert method == "get" or (path, method) in PLANNED_WRITES, (
                path,
                method,
            )


def test_a_bad_trace_header_is_replaced(client):
    response = client.get("/api/v1/health", headers={"X-Trace-ID": "not a trace!"})

    assert TRACE.fullmatch(response.headers["X-Trace-ID"])


def test_capabilities_names_blocked_adapters(client):
    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    body = response.json()
    # Writes exist since M3, so the capability must not claim a read-only server.
    assert body["read_only"] is False
    assert body["speech"]["available"] is False
    assert body["ocr"]["available"] is False
