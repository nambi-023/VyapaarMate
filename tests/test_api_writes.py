"""Write endpoints: permission, idempotency, state and money."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from api.deps import get_conn
from api.main import app
from auth import passwords
from database import repositories
from helpers import install_stub

PASSWORD = "correct-horse"


def _key() -> str:
    return "k-" + uuid.uuid4().hex


@pytest.fixture
def api(db, monkeypatch):
    conn, business = db
    install_stub(monkeypatch)
    app.dependency_overrides[get_conn] = lambda: conn
    with TestClient(app) as client:
        setup = client.post(
            "/api/v1/auth/setup",
            json={"name": "Owner", "email": "owner@local", "password": PASSWORD},
        )
        assert setup.status_code == 201, setup.text
        client.headers["X-CSRF-Token"] = setup.json()["csrf_token"]
        yield client, conn, business
    app.dependency_overrides.clear()


def _make_user(conn, business, role: str, email: str) -> int:
    user_id = repositories.create_user(
        conn,
        business_id=business["id"],
        name=role.title(),
        role=role,
        email=email,
        password_hash=passwords.hash_password(PASSWORD),
    )
    repositories.ensure_membership(
        conn, user_id=user_id, business_id=business["id"], role=role
    )
    conn.commit()
    return user_id


def _login(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    return client


def _prepare(client, text: str = "2 packet parle-g") -> dict:
    response = client.post(
        "/api/v1/orders",
        json={"text": text},
        headers={"Idempotency-Key": _key()},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _stock(conn, sku: str = "P007") -> int:
    return int(
        conn.execute("SELECT stock_qty FROM products WHERE sku = ?", (sku,)).fetchone()[
            "stock_qty"
        ]
    )


def test_prepare_creates_one_draft(api):
    client, _conn, _business = api
    response = client.post(
        "/api/v1/orders",
        json={"text": "2 packet parle-g"},
        headers={"Idempotency-Key": _key()},
    )

    assert response.status_code == 201
    order = response.json()
    assert order["status"] == "AWAITING_APPROVAL"
    assert order["items"][0]["product_id"] == "P007"
    assert order["total_paise"] == 5_000
    assert order["input_type"] == "api"


def test_prepare_accepts_settled_lines_without_text(api):
    client, _conn, _business = api
    response = client.post(
        "/api/v1/orders",
        json={
            "items": [
                {
                    "raw": "Parle-G Biscuits 250g",
                    "product_phrase": "Parle-G Biscuits 250g",
                    "quantity": 2,
                }
            ]
        },
        headers={"Idempotency-Key": _key()},
    )

    assert response.status_code == 201, response.text
    order = response.json()
    assert order["status"] == "AWAITING_APPROVAL"
    assert order["items"][0]["product_id"] == "P007"
    assert order["total_paise"] == 5_000


def test_a_write_without_an_idempotency_key_is_refused(api):
    client, _conn, _business = api
    response = client.post("/api/v1/orders", json={"text": "2 packet parle-g"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "idempotency_key_required"


def test_a_replay_returns_the_stored_response(api):
    client, conn, _business = api
    key = _key()

    first = client.post(
        "/api/v1/orders", json={"text": "2 packet parle-g"}, headers={"Idempotency-Key": key}
    )
    second = client.post(
        "/api/v1/orders", json={"text": "2 packet parle-g"}, headers={"Idempotency-Key": key}
    )

    assert first.status_code == second.status_code == 201
    assert second.headers["Idempotent-Replay"] == "true"
    assert second.json()["id"] == first.json()["id"]
    assert conn.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"] == 1


def test_the_same_key_for_a_different_body_is_a_conflict(api):
    client, _conn, _business = api
    key = _key()
    client.post(
        "/api/v1/orders", json={"text": "2 packet parle-g"}, headers={"Idempotency-Key": key}
    )

    response = client.post(
        "/api/v1/orders", json={"text": "1 kg sugar"}, headers={"Idempotency-Key": key}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "idempotency_conflict"


def test_operator_can_prepare_but_cannot_approve(api):
    client, conn, business = api
    _make_user(conn, business, "operator", "operator@local")
    operator = _login("operator@local")

    order = _prepare(operator)
    response = operator.post(
        f"/api/v1/orders/{order['id']}/approve",
        json={},
        headers={"Idempotency-Key": _key()},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_approval_verifies_and_a_replay_does_not_move_stock_twice(api):
    client, conn, _business = api
    order = _prepare(client)
    before = _stock(conn)
    key = _key()

    first = client.post(
        f"/api/v1/orders/{order['id']}/approve",
        json={"note": "checked"},
        headers={"Idempotency-Key": key},
    )
    second = client.post(
        f"/api/v1/orders/{order['id']}/approve",
        json={"note": "checked"},
        headers={"Idempotency-Key": key},
    )

    assert first.status_code == 200
    assert first.json()["verification"]["verified"] is True
    assert first.json()["order"]["status"] == "COMPLETED"
    assert second.headers["Idempotent-Replay"] == "true"
    assert _stock(conn) == before - 2
    approvals = conn.execute(
        "SELECT COUNT(*) AS c FROM approvals WHERE order_id = ?", (order["id"],)
    ).fetchone()["c"]
    assert approvals == 1


def test_reject_changes_no_stock(api):
    client, conn, _business = api
    order = _prepare(client)
    before = _stock(conn)

    response = client.post(
        f"/api/v1/orders/{order['id']}/reject",
        json={"note": "customer cancelled"},
        headers={"Idempotency-Key": _key()},
    )

    assert response.status_code == 200
    assert response.json()["order"]["status"] == "REJECTED"
    assert _stock(conn) == before


def test_cancel_returns_the_stock(api):
    client, conn, _business = api
    before = _stock(conn)
    order = _prepare(client)
    client.post(
        f"/api/v1/orders/{order['id']}/approve",
        json={},
        headers={"Idempotency-Key": _key()},
    )
    assert _stock(conn) == before - 2

    response = client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        json={"note": "returned"},
        headers={"Idempotency-Key": _key()},
    )

    assert response.status_code == 200
    assert response.json()["order"]["status"] == "CANCELLED"
    assert _stock(conn) == before


def test_approving_a_rejected_order_is_a_state_conflict(api):
    client, conn, _business = api
    order = _prepare(client)
    client.post(
        f"/api/v1/orders/{order['id']}/reject",
        json={},
        headers={"Idempotency-Key": _key()},
    )
    key = _key()

    response = client.post(
        f"/api/v1/orders/{order['id']}/approve",
        json={},
        headers={"Idempotency-Key": key},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_state"
    # The failed attempt left no idempotency row, so a corrected retry can run.
    row = conn.execute(
        "SELECT id FROM idempotency_records WHERE idempotency_key = ?", (key,)
    ).fetchone()
    assert row is None


def test_payment_reduces_the_balance_once_and_refuses_overpayment(api):
    client, conn, _business = api
    key = _key()

    first = client.post(
        "/api/v1/customers/C002/payments",
        json={"amount_paise": 5_000, "method": "upi", "reference": "UPI-1"},
        headers={"Idempotency-Key": key},
    )
    second = client.post(
        "/api/v1/customers/C002/payments",
        json={"amount_paise": 5_000, "method": "upi", "reference": "UPI-1"},
        headers={"Idempotency-Key": key},
    )
    too_much = client.post(
        "/api/v1/customers/C002/payments",
        json={"amount_paise": 999_999},
        headers={"Idempotency-Key": _key()},
    )

    assert first.status_code == 201
    assert first.json()["balance_after_paise"] == 275_000
    assert second.headers["Idempotent-Replay"] == "true"
    assert too_much.status_code == 422
    payments = conn.execute(
        "SELECT COUNT(*) AS c FROM payments WHERE amount_minor = 5000"
    ).fetchone()["c"]
    assert payments == 1


def test_stock_movement_rules(api):
    client, conn, _business = api
    before = _stock(conn, "P010")

    incoming = client.post(
        "/api/v1/stock/movements",
        json={"sku": "P010", "delta": 5, "reason": "restock", "note": "bill 9"},
        headers={"Idempotency-Key": _key()},
    )
    damage = client.post(
        "/api/v1/stock/movements",
        json={"sku": "P010", "delta": -2, "reason": "damage"},
        headers={"Idempotency-Key": _key()},
    )
    wrong_reason = client.post(
        "/api/v1/stock/movements",
        json={"sku": "P010", "delta": 1, "reason": "damage"},
        headers={"Idempotency-Key": _key()},
    )
    too_much = client.post(
        "/api/v1/stock/movements",
        json={"sku": "P010", "delta": -999, "reason": "damage"},
        headers={"Idempotency-Key": _key()},
    )

    assert incoming.status_code == 201
    assert damage.status_code == 201
    assert wrong_reason.status_code == 422
    assert too_much.status_code == 422
    assert _stock(conn, "P010") == before + 3


def test_warehouse_can_move_stock_but_not_take_payment(api):
    _client, conn, business = api
    _make_user(conn, business, "warehouse", "warehouse@local")
    warehouse = _login("warehouse@local")

    stock = warehouse.post(
        "/api/v1/stock/movements",
        json={"sku": "P010", "delta": 1, "reason": "restock"},
        headers={"Idempotency-Key": _key()},
    )
    payment = warehouse.post(
        "/api/v1/customers/C002/payments",
        json={"amount_paise": 1_000},
        headers={"Idempotency-Key": _key()},
    )
    prepare = warehouse.post(
        "/api/v1/orders",
        json={"text": "1 kg sugar"},
        headers={"Idempotency-Key": _key()},
    )

    assert stock.status_code == 201
    assert payment.status_code == 403
    assert prepare.status_code == 403


def test_accountant_can_take_payment_but_not_prepare(api):
    _client, conn, business = api
    _make_user(conn, business, "accountant", "accountant@local")
    accountant = _login("accountant@local")

    payment = accountant.post(
        "/api/v1/customers/C002/payments",
        json={"amount_paise": 1_000},
        headers={"Idempotency-Key": _key()},
    )
    prepare = accountant.post(
        "/api/v1/orders",
        json={"text": "1 kg sugar"},
        headers={"Idempotency-Key": _key()},
    )

    assert payment.status_code == 201
    assert prepare.status_code == 403


def test_an_order_from_another_business_is_not_found(api):
    client, conn, _business = api
    conn.execute("INSERT INTO businesses (name, type) VALUES ('Other shop', 'retailer')")
    other_id = int(
        conn.execute(
            "SELECT id FROM businesses WHERE name = 'Other shop'"
        ).fetchone()["id"]
    )
    other_order = repositories.create_order(
        conn,
        business_id=other_id,
        customer_id=None,
        raw_message="other",
        language="en",
        lines=[],
        status="AWAITING_APPROVAL",
        total_minor=None,
    )
    conn.commit()

    response = client.post(
        f"/api/v1/orders/{other_order}/approve",
        json={},
        headers={"Idempotency-Key": _key()},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_a_client_supplied_business_id_is_rejected(api):
    client, _conn, _business = api
    response = client.post(
        "/api/v1/orders",
        json={"text": "1 kg sugar", "business_id": 99},
        headers={"Idempotency-Key": _key()},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


# --------------------------------------------------------- delivery and returns (W1)


def _approve(client, order_id: int) -> dict:
    response = client.post(
        f"/api/v1/orders/{order_id}/approve",
        json={},
        headers={"Idempotency-Key": _key()},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_delivery_end_to_end_with_proof_and_cod(api):
    client, conn, _business = api
    order = _prepare(client)
    _approve(client, order["id"])
    item_id = order["items"][0]["id"]
    key = _key()

    created = client.post(
        f"/api/v1/orders/{order['id']}/deliveries",
        json={
            "courier": "Local auto",
            "route": "North",
            "cod_amount_paise": 5000,
            "lines": [{"order_item_id": item_id, "quantity": 1}],
        },
        headers={"Idempotency-Key": key},
    )
    replay = client.post(
        f"/api/v1/orders/{order['id']}/deliveries",
        json={
            "courier": "Local auto",
            "route": "North",
            "cod_amount_paise": 5000,
            "lines": [{"order_item_id": item_id, "quantity": 1}],
        },
        headers={"Idempotency-Key": key},
    )

    assert created.status_code == 201, created.text
    assert replay.headers["Idempotent-Replay"] == "true"
    delivery = created.json()
    assert delivery["status"] == "PENDING"
    assert conn.execute("SELECT COUNT(*) AS c FROM deliveries").fetchone()["c"] == 1

    dispatched = client.post(
        f"/api/v1/deliveries/{delivery['id']}/status",
        json={"status": "DISPATCHED"},
        headers={"Idempotency-Key": _key()},
    )
    assert dispatched.status_code == 200

    no_proof = client.post(
        f"/api/v1/deliveries/{delivery['id']}/status",
        json={"status": "DELIVERED"},
        headers={"Idempotency-Key": _key()},
    )
    assert no_proof.status_code == 422

    delivered = client.post(
        f"/api/v1/deliveries/{delivery['id']}/status",
        json={"status": "DELIVERED", "pod_name": "Ravi", "cod_collected_paise": 5000},
        headers={"Idempotency-Key": _key()},
    )
    assert delivered.status_code == 200, delivered.text
    assert delivered.json()["pod_name"] == "Ravi"
    assert delivered.json()["cod_collected_paise"] == 5000

    summary = client.get(f"/api/v1/orders/{order['id']}/delivery-summary")
    assert summary.status_code == 200
    body = summary.json()
    assert body["lines"][0]["delivered_qty"] == 1
    assert body["lines"][0]["remaining_qty"] == 1
    assert body["has_backorder"] is True

    listed = client.get("/api/v1/deliveries")
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == delivery["id"]


def test_return_end_to_end_with_credit_refund(api):
    client, conn, _business = api
    order = _prepare_customer(client, "2 packet parle-g", "C002")
    _approve(client, order["id"])
    item_id = order["items"][0]["id"]
    before = int(
        conn.execute("SELECT unpaid_minor FROM customers WHERE key = 'C002'").fetchone()[
            "unpaid_minor"
        ]
    )

    response = client.post(
        f"/api/v1/orders/{order['id']}/returns",
        json={
            "lines": [{"order_item_id": item_id, "quantity": 2, "condition": "resellable"}],
            "reason": "customer_changed_mind",
            "refund_method": "credit",
            "refund_paise": 5000,
        },
        headers={"Idempotency-Key": _key()},
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["refund_paise"] == 5000
    assert body["items"][0]["sku"] == "P007"
    after = int(
        conn.execute("SELECT unpaid_minor FROM customers WHERE key = 'C002'").fetchone()[
            "unpaid_minor"
        ]
    )
    assert after == before - 5000
    assert client.get("/api/v1/returns").status_code == 200


def test_delivery_role_can_update_delivery_but_not_prepare(api):
    _client, conn, business = api
    _make_user(conn, business, "delivery", "driver@local")
    driver = _login("driver@local")
    owner_order = _prepare(_client)
    _approve(_client, owner_order["id"])
    delivery = _client.post(
        f"/api/v1/orders/{owner_order['id']}/deliveries",
        json={},
        headers={"Idempotency-Key": _key()},
    ).json()

    update = driver.post(
        f"/api/v1/deliveries/{delivery['id']}/status",
        json={"status": "DISPATCHED"},
        headers={"Idempotency-Key": _key()},
    )
    prepare = driver.post(
        "/api/v1/orders",
        json={"text": "1 kg sugar"},
        headers={"Idempotency-Key": _key()},
    )

    assert update.status_code == 200, update.text
    assert prepare.status_code == 403


def test_an_accountant_cannot_record_a_return(api):
    _client, conn, business = api
    _make_user(conn, business, "accountant", "books@local")
    accountant = _login("books@local")
    order = _prepare(_client)
    _approve(_client, order["id"])

    response = accountant.post(
        f"/api/v1/orders/{order['id']}/returns",
        json={
            "lines": [{"order_item_id": order["items"][0]["id"], "quantity": 1}],
            "reason": "other",
        },
        headers={"Idempotency-Key": _key()},
    )

    assert response.status_code == 403


def _prepare_customer(client, text: str, customer_key: str) -> dict:
    response = client.post(
        "/api/v1/orders",
        json={"text": text, "customer_key": customer_key},
        headers={"Idempotency-Key": _key()},
    )
    assert response.status_code == 201, response.text
    return response.json()
