"""Completed orders can be cancelled with a verified stock return, and billed."""

from __future__ import annotations

import pytest

from core.approval import ApprovalError, cancel, commit
from database import repositories
from helpers import install_stub, prepared
from services.invoice_service import invoice_html, invoice_text


@pytest.fixture
def stub(monkeypatch):
    return install_stub(monkeypatch)


def stock_of(conn, sku: str) -> int:
    row = conn.execute("SELECT stock_qty FROM products WHERE sku = ?", (sku,)).fetchone()
    return int(row["stock_qty"])


def completed_order(conn, business, text: str = "2 packet parle-g") -> int:
    order = prepared(conn, business, text)
    commit(conn, order["db_order_id"], idempotency_key=f"key-{order['db_order_id']}")
    return int(order["db_order_id"])


def test_cancel_returns_stock_and_verifies(db, stub):
    conn, business = db
    before = stock_of(conn, "P007")
    order_id = completed_order(conn, business)

    assert stock_of(conn, "P007") == before - 2
    verification = cancel(conn, order_id, note="customer returned the bags")

    assert verification.ok is True
    assert verification.verified is True
    assert verification.status == "CANCELLED"
    assert stock_of(conn, "P007") == before
    assert verification.stock_after["P007"] == before

    stored = repositories.get_order(conn, order_id)
    assert stored["status"] == "CANCELLED"

    movement = repositories.list_stock_movements(conn, business["id"], limit=1)[0]
    assert movement["reason"] == "cancellation"
    assert movement["delta"] == 2
    assert movement["order_id"] == order_id


def test_cannot_cancel_an_order_that_was_never_completed(db, stub):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g")

    with pytest.raises(ApprovalError):
        cancel(conn, order["db_order_id"])

    assert stock_of(conn, "P007") == 60
    assert repositories.get_order(conn, order["db_order_id"])["status"] == "AWAITING_APPROVAL"


def test_cancelling_twice_is_refused(db, stub):
    conn, business = db
    order_id = completed_order(conn, business)
    cancel(conn, order_id)

    with pytest.raises(ApprovalError):
        cancel(conn, order_id)


def test_cancelled_order_is_excluded_from_sales_and_revenue(db, stub):
    conn, business = db
    order_id = completed_order(conn, business)

    assert repositories.completed_totals(conn, business["id"])["orders"] == 1
    cancel(conn, order_id)

    totals = repositories.completed_totals(conn, business["id"])
    assert totals["orders"] == 0
    assert totals["revenue_minor"] == 0
    assert repositories.sales_by_product(conn, business["id"]) == []


def test_invoice_is_built_from_the_stored_order(db, stub):
    conn, business = db
    order_id = completed_order(conn, business)
    order = repositories.get_order(conn, order_id)

    text = invoice_text(conn, order, business, "Walk-in customer")
    html = invoice_html(conn, order, business, "Walk-in customer")

    assert f"#{order_id}" in text
    assert "Parle-G" in text
    assert "₹50.00" in text
    assert "not a gst invoice" in text.lower()

    assert f"#{order_id}" in html
    assert "Parle-G" in html
    assert "₹50.00" in html
