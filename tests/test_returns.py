"""M8 W1 customer returns: partial, damaged, refunds, swaps and permissions."""

from __future__ import annotations

import pytest

from application import returns as return_use_cases
from application.context import system_context
from application.errors import Conflict, Forbidden, InvalidInput, NotFound
from core.approval import commit
from database import repositories
from helpers import install_stub, prepared


@pytest.fixture
def stub(monkeypatch):
    return install_stub(monkeypatch)


def stock_of(conn, sku: str) -> int:
    row = conn.execute("SELECT stock_qty FROM products WHERE sku = ?", (sku,)).fetchone()
    return int(row["stock_qty"])


def completed(conn, business, text: str = "2 packet parle-g", customer=None) -> dict:
    order = prepared(conn, business, text, customer=customer)
    commit(conn, order["db_order_id"], idempotency_key=f"key-{order['db_order_id']}")
    return repositories.get_order(conn, int(order["db_order_id"]))


def test_partial_return_puts_the_units_back_and_records_it(db, stub):
    conn, business = db
    ctx = system_context(business)
    before = stock_of(conn, "P007")
    order = completed(conn, business)
    assert stock_of(conn, "P007") == before - 2
    item = order["items"][0]

    result = return_use_cases.record_return(
        conn,
        ctx,
        order["id"],
        [{"order_item_id": item["id"], "quantity": 1, "condition": "resellable"}],
        reason="customer_changed_mind",
    )

    assert result["order_id"] == order["id"]
    assert result["items"][0]["quantity"] == 1
    assert result["refund_method"] == "none"
    assert stock_of(conn, "P007") == before - 1
    movement = repositories.list_stock_movements(conn, business["id"], limit=1)[0]
    assert movement["reason"] == "return"
    assert movement["delta"] == 1

    # The rest of the line can still be returned.
    again = return_use_cases.record_return(
        conn,
        ctx,
        order["id"],
        [{"order_item_id": item["id"], "quantity": 1, "condition": "resellable"}],
        reason="other",
    )
    assert again["id"] != result["id"]
    assert stock_of(conn, "P007") == before


def test_a_return_cannot_exceed_the_approved_quantity(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business)
    item = order["items"][0]

    with pytest.raises(InvalidInput):
        return_use_cases.record_return(
            conn,
            ctx,
            order["id"],
            [{"order_item_id": item["id"], "quantity": 3, "condition": "resellable"}],
            reason="other",
        )
    assert stock_of(conn, "P007") == 58


def test_damaged_return_is_received_and_written_off(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business, "1 packet parle-g")
    item = order["items"][0]
    after_sale = stock_of(conn, "P007")

    result = return_use_cases.record_return(
        conn,
        ctx,
        order["id"],
        [{"order_item_id": item["id"], "quantity": 1, "condition": "damaged"}],
        reason="damaged",
    )

    assert stock_of(conn, "P007") == after_sale
    reasons = [
        row["reason"]
        for row in repositories.list_stock_movements(conn, business["id"], limit=2)
    ]
    assert reasons == ["damage", "return"]
    assert result["items"][0]["condition"] == "damaged"


def test_a_credit_refund_reduces_the_balance_once(db, stub):
    conn, business = db
    ctx = system_context(business)
    from services.customer_service import find_customer

    customer = find_customer(conn, "C002")
    order = completed(conn, business, "2 packet parle-g", customer=customer)
    item = order["items"][0]
    before = int(repositories.get_customer(conn, business["id"], "C002")["unpaid_minor"])

    result = return_use_cases.record_return(
        conn,
        ctx,
        order["id"],
        [{"order_item_id": item["id"], "quantity": 2, "condition": "resellable"}],
        reason="customer_changed_mind",
        refund_method="credit",
        refund_paise=5000,
    )

    after = int(repositories.get_customer(conn, business["id"], "C002")["unpaid_minor"])
    assert result["refund_paise"] == 5000
    assert after == before - 5000
    note = conn.execute(
        "SELECT amount_minor, method FROM payments ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert note["amount_minor"] == -5000
    assert note["method"] == "credit_note"


def test_a_cash_refund_does_not_touch_the_balance(db, stub):
    conn, business = db
    ctx = system_context(business)
    from services.customer_service import find_customer

    customer = find_customer(conn, "C002")
    order = completed(conn, business, "2 packet parle-g", customer=customer)
    item = order["items"][0]
    before = int(repositories.get_customer(conn, business["id"], "C002")["unpaid_minor"])

    result = return_use_cases.record_return(
        conn,
        ctx,
        order["id"],
        [{"order_item_id": item["id"], "quantity": 2, "condition": "resellable"}],
        reason="customer_changed_mind",
        refund_method="cash",
        refund_paise=3000,
    )

    after = int(repositories.get_customer(conn, business["id"], "C002")["unpaid_minor"])
    assert result["refund_method"] == "cash"
    assert after == before


def test_credit_refund_above_the_outstanding_is_refused(db, stub):
    conn, business = db
    ctx = system_context(business)
    from services.customer_service import find_customer

    customer = find_customer(conn, "C002")
    order = completed(conn, business, "2 packet parle-g", customer=customer)
    item = order["items"][0]

    with pytest.raises(InvalidInput):
        return_use_cases.record_return(
            conn,
            ctx,
            order["id"],
            [{"order_item_id": item["id"], "quantity": 2, "condition": "resellable"}],
            reason="other",
            refund_method="credit",
            refund_paise=999_999,
        )
    assert conn.execute("SELECT COUNT(*) AS c FROM returns").fetchone()["c"] == 0


def test_a_wrong_item_swap_returns_one_item_and_issues_another(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business, "1 packet parle-g")
    item = order["items"][0]
    parle_before = stock_of(conn, "P007")
    colgate_before = stock_of(conn, "P009")

    result = return_use_cases.record_return(
        conn,
        ctx,
        order["id"],
        [{"order_item_id": item["id"], "quantity": 1, "condition": "resellable"}],
        reason="wrong_item",
        replacement_sku="P009",
        replacement_qty=1,
    )

    assert result["replacement_sku"] == "P009"
    assert result["replacement_qty"] == 1
    assert stock_of(conn, "P007") == parle_before + 1
    assert stock_of(conn, "P009") == colgate_before - 1
    swap = repositories.list_stock_movements(conn, business["id"], limit=1)[0]
    assert swap["reason"] == "swap_out"


def test_a_swap_without_enough_replacement_stock_changes_nothing(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business, "1 packet parle-g")
    item = order["items"][0]
    stock_before = stock_of(conn, "P007")

    with pytest.raises(InvalidInput):
        return_use_cases.record_return(
            conn,
            ctx,
            order["id"],
            [{"order_item_id": item["id"], "quantity": 1, "condition": "resellable"}],
            reason="wrong_item",
            replacement_sku="P009",
            replacement_qty=999,
        )

    assert stock_of(conn, "P007") == stock_before
    assert conn.execute("SELECT COUNT(*) AS c FROM returns").fetchone()["c"] == 0


def test_an_order_that_is_not_completed_cannot_take_a_return(db, stub):
    conn, business = db
    ctx = system_context(business)
    draft = prepared(conn, business, "1 packet parle-g")
    order = repositories.get_order(conn, draft["db_order_id"])

    with pytest.raises(Conflict):
        return_use_cases.record_return(
            conn,
            ctx,
            order["id"],
            [{"order_item_id": order["items"][0]["id"], "quantity": 1}],
            reason="other",
        )


def test_another_business_cannot_see_or_return_the_order(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business)
    other = dict(business)
    other["id"] = business["id"] + 999
    other_ctx = system_context(other)

    with pytest.raises(NotFound):
        return_use_cases.record_return(
            conn,
            other_ctx,
            order["id"],
            [{"order_item_id": order["items"][0]["id"], "quantity": 1}],
            reason="other",
        )


def test_a_role_without_returns_write_is_refused(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business)
    readonly = type(ctx)(
        business_id=ctx.business_id,
        business_name=ctx.business_name,
        business_type=ctx.business_type,
        role="accountant",
        actor="accountant@local",
        permissions=frozenset({"orders.read", "reports.read"}),
    )

    with pytest.raises(Forbidden):
        return_use_cases.record_return(
            conn,
            readonly,
            order["id"],
            [{"order_item_id": order["items"][0]["id"], "quantity": 1}],
            reason="other",
        )
    # Reading is still allowed.
    assert return_use_cases.list_returns(conn, readonly) == []
