"""M8 W1 dispatch and delivery: partial delivery, POD, backorder, COD, roles."""

from __future__ import annotations

import pytest

from application import delivery as delivery_use_cases
from application.context import system_context
from application.errors import Conflict, Forbidden, InvalidInput, NotFound
from core.approval import commit
from database import repositories
from helpers import install_stub, prepared


@pytest.fixture
def stub(monkeypatch):
    return install_stub(monkeypatch)


def completed(conn, business, text: str = "2 packet parle-g") -> dict:
    order = prepared(conn, business, text)
    commit(conn, order["db_order_id"], idempotency_key=f"key-{order['db_order_id']}")
    return repositories.get_order(conn, int(order["db_order_id"]))


def test_a_partial_delivery_leaves_a_real_backorder(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business, "2 packet parle-g")
    item = order["items"][0]

    delivery = delivery_use_cases.create_delivery(
        conn,
        ctx,
        order["id"],
        courier="Local auto",
        route="North",
        lines=[{"order_item_id": item["id"], "quantity": 1}],
    )

    assert delivery["status"] == "PENDING"
    assert delivery["items"][0]["quantity"] == 1
    summary = delivery_use_cases.delivery_summary(conn, ctx, order["id"])
    assert summary["lines"][0]["remaining_qty"] == 2
    assert summary["has_backorder"] is True

    dispatched = delivery_use_cases.update_delivery(
        conn, ctx, delivery["id"], "DISPATCHED", note="left the shop"
    )
    assert dispatched["status"] == "DISPATCHED"
    assert dispatched["events"][-1]["status"] == "DISPATCHED"

    delivered = delivery_use_cases.update_delivery(
        conn, ctx, delivery["id"], "DELIVERED", pod_name="Ravi"
    )
    assert delivered["status"] == "DELIVERED"
    assert delivered["pod_name"] == "Ravi"
    assert delivered["delivered_at"]

    summary = delivery_use_cases.delivery_summary(conn, ctx, order["id"])
    assert summary["lines"][0]["delivered_qty"] == 1
    assert summary["lines"][0]["remaining_qty"] == 1
    assert summary["has_backorder"] is True

    second = delivery_use_cases.create_delivery(conn, ctx, order["id"])
    assert second["items"][0]["quantity"] == 1
    delivery_use_cases.update_delivery(
        conn, ctx, second["id"], "DELIVERED", pod_name="Ravi"
    )
    summary = delivery_use_cases.delivery_summary(conn, ctx, order["id"])
    assert summary["lines"][0]["remaining_qty"] == 0
    assert summary["has_backorder"] is False


def test_proof_of_delivery_is_required(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business)
    delivery = delivery_use_cases.create_delivery(conn, ctx, order["id"])

    with pytest.raises(InvalidInput):
        delivery_use_cases.update_delivery(conn, ctx, delivery["id"], "DELIVERED")

    stored = delivery_use_cases.get_delivery(conn, ctx, delivery["id"])
    assert stored["status"] == "PENDING"


def test_cod_is_recorded_and_cannot_exceed_the_order(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business, "2 packet parle-g")  # ₹50

    with pytest.raises(InvalidInput):
        delivery_use_cases.create_delivery(
            conn, ctx, order["id"], cod_amount_paise=6000
        )

    delivery = delivery_use_cases.create_delivery(
        conn, ctx, order["id"], cod_amount_paise=5000
    )
    assert delivery["cod_amount_paise"] == 5000

    with pytest.raises(InvalidInput):
        delivery_use_cases.update_delivery(
            conn,
            ctx,
            delivery["id"],
            "DELIVERED",
            pod_name="Ravi",
            cod_collected_paise=6000,
        )

    delivered = delivery_use_cases.update_delivery(
        conn,
        ctx,
        delivery["id"],
        "DELIVERED",
        pod_name="Ravi",
        cod_collected_paise=5000,
    )
    assert delivered["cod_collected_paise"] == 5000
    assert delivered["cod_collected_at"]
    # COD is recorded, not collected by the software: no payment row appears.
    assert conn.execute("SELECT COUNT(*) AS c FROM payments").fetchone()["c"] == 0


def test_an_illegal_delivery_transition_is_refused(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business)
    delivery = delivery_use_cases.create_delivery(conn, ctx, order["id"])
    delivery_use_cases.update_delivery(
        conn, ctx, delivery["id"], "DELIVERED", pod_name="Ravi"
    )

    with pytest.raises(Conflict):
        delivery_use_cases.update_delivery(conn, ctx, delivery["id"], "DISPATCHED")


def test_a_failed_delivery_can_be_retried(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business)
    delivery = delivery_use_cases.create_delivery(conn, ctx, order["id"])

    failed = delivery_use_cases.update_delivery(
        conn, ctx, delivery["id"], "FAILED", pod_note="shop closed"
    )
    assert failed["failed_at"]
    retried = delivery_use_cases.update_delivery(conn, ctx, delivery["id"], "DISPATCHED")
    assert retried["status"] == "DISPATCHED"
    assert [event["status"] for event in retried["events"]] == [
        "PENDING",
        "FAILED",
        "DISPATCHED",
    ]


def test_nothing_is_copied_twice_when_everything_is_already_promised(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business)
    delivery_use_cases.create_delivery(conn, ctx, order["id"])

    with pytest.raises(Conflict) as error:
        delivery_use_cases.create_delivery(conn, ctx, order["id"])
    assert error.value.code == "nothing_left_to_deliver"


def test_a_draft_order_cannot_be_dispatched(db, stub):
    conn, business = db
    ctx = system_context(business)
    draft = prepared(conn, business)

    with pytest.raises(Conflict):
        delivery_use_cases.create_delivery(conn, ctx, draft["db_order_id"])


def test_another_business_cannot_read_the_delivery(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business)
    delivery = delivery_use_cases.create_delivery(conn, ctx, order["id"])

    other = dict(business)
    other["id"] = business["id"] + 999
    with pytest.raises(NotFound):
        delivery_use_cases.get_delivery(conn, system_context(other), delivery["id"])


def test_a_role_without_delivery_write_is_refused(db, stub):
    conn, business = db
    ctx = system_context(business)
    order = completed(conn, business)
    accountant = type(ctx)(
        business_id=ctx.business_id,
        business_name=ctx.business_name,
        business_type=ctx.business_type,
        role="accountant",
        actor="accountant@local",
        permissions=frozenset({"orders.read", "reports.read"}),
    )

    with pytest.raises(Forbidden):
        delivery_use_cases.create_delivery(conn, accountant, order["id"])
    assert delivery_use_cases.list_deliveries(conn, accountant) == []
