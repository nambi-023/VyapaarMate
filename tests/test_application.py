"""Application use-cases: the contract both interfaces share."""

from __future__ import annotations

import pytest

import order_engine
from application import catalogue, customers, orders, reports
from application.context import system_context
from application.errors import InvalidInput, NotFound
from core.approval import commit
from database import repositories
from helpers import install_stub


@pytest.fixture
def stub(monkeypatch):
    return install_stub(monkeypatch)


def test_prepare_use_case_returns_the_engine_draft(db, stub):
    conn, business = db
    ctx = system_context(business)

    via_use_case = orders.prepare_order_for(conn, ctx, "2 packet parle-g")
    direct = order_engine.prepare_order("2 packet parle-g", business=business, conn=conn)

    assert via_use_case["status"] == direct["status"]
    assert via_use_case["total_paise"] == direct["total_paise"] == 5_000
    assert len(via_use_case["items"]) == len(direct["items"]) == 1
    assert via_use_case["items"][0]["product_id"] == direct["items"][0]["product_id"] == "P007"


def test_prepare_requires_a_message(db):
    conn, business = db
    with pytest.raises(InvalidInput):
        orders.prepare_order_for(conn, system_context(business), "   ")


def test_prepare_with_an_unknown_customer_is_not_found(db):
    conn, business = db
    with pytest.raises(NotFound):
        orders.prepare_order_for(
            conn, system_context(business), "1 kg sugar", customer_key="NOPE"
        )


def test_order_read_is_scoped_to_the_business(db):
    conn, business = db
    conn.execute(
        "INSERT INTO businesses (name, type) VALUES ('Other shop', 'retailer')"
    )
    other_id = int(
        conn.execute("SELECT id FROM businesses WHERE name = 'Other shop'").fetchone()["id"]
    )
    other_order = repositories.create_order(
        conn,
        business_id=other_id,
        customer_id=None,
        raw_message="other shop order",
        language="en",
        lines=[],
        status="AWAITING_APPROVAL",
        total_minor=None,
    )

    with pytest.raises(NotFound):
        orders.get_order(conn, system_context(business), other_order)


def test_product_read_rejects_an_unknown_sku(db):
    conn, business = db
    with pytest.raises(NotFound):
        catalogue.get_product(conn, system_context(business), "P999")


def test_limit_is_validated(db):
    conn, business = db
    with pytest.raises(InvalidInput):
        orders.list_orders(conn, system_context(business), limit=0)


def test_report_summary_after_a_verified_approval(db, stub):
    conn, business = db
    ctx = system_context(business)
    prepared = orders.prepare_order_for(conn, ctx, "2 packet parle-g")
    commit(conn, prepared["db_order_id"], idempotency_key="application-report")

    summary = reports.summary(conn, ctx)

    assert summary["completed_orders"] == 1
    assert summary["revenue_paise"] == 5_000
    assert summary["units_sold"] == 2


def test_customer_view_keeps_paise_and_available_credit(db):
    conn, business = db
    ctx = system_context(business)

    kumar = customers.get_customer(conn, ctx, "C002")

    assert kumar["credit_limit_paise"] == 300_000
    assert kumar["unpaid_paise"] == 280_000
    assert kumar["available_credit_paise"] == 20_000
    keys = {row["key"] for row in customers.list_customers(conn, ctx)}
    assert keys == {"C001", "C002", "C003"}


def test_order_view_resolves_the_database_id_to_a_sku(db, stub):
    conn, business = db
    ctx = system_context(business)
    prepared = orders.prepare_order_for(conn, ctx, "2 packet parle-g")

    view = orders.get_order(conn, ctx, prepared["db_order_id"])

    assert view["items"][0]["product_id"] == "P007"
    assert view["total_paise"] == 5_000
    assert all(isinstance(item["unit_price_paise"], int) for item in view["items"])


def test_unknown_status_is_rejected(db):
    conn, business = db
    with pytest.raises(InvalidInput):
        orders.list_orders(conn, system_context(business), status="NOT_A_STATUS")
