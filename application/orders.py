"""Order use-cases.

`prepare_order_for` is a write of a draft only; it never moves stock. Approval
stays in `core.approval`. Reads resolve database row ids to SKUs so a caller can
name a product without knowing the local schema.
"""

from __future__ import annotations

import sqlite3
from dataclasses import asdict

from application import customers as customer_use_cases
from application.context import ActorContext
from application.errors import Conflict, InvalidInput, NotFound
from core import approval
from core.state_machine import STATES, to_canonical
from database import repositories
from order_engine import prepare_order

MAX_ORDER_LIMIT = 200


def _order_view(conn: sqlite3.Connection, ctx: ActorContext, order: dict) -> dict:
    sku_by_row = repositories.product_sku_map(conn, ctx.business_id)
    customer_rows = {
        int(row["id"]): row
        for row in repositories.customer_rows(conn, ctx.business_id)
    }
    customer = None
    if order.get("customer_id"):
        row = customer_rows.get(int(order["customer_id"]))
        if row is not None:
            customer = {"key": str(row["key"]), "name": str(row["name"])}

    items = []
    for item in order.get("items", []):
        row_id = item.get("product_id")
        items.append(
            {
                "id": int(item["id"]),
                "product_id": sku_by_row.get(int(row_id)) if row_id else None,
                "raw_name": item["raw_name"],
                "requested_qty": int(item["requested_qty"] or 0),
                "approved_qty": item["approved_qty"],
                "unit_price_paise": item["unit_price_minor"],
                "line_total_paise": item["line_total_minor"],
                "match_score": item["match_score"],
                "match_label": item["match_label"],
                "status": item["status"],
            }
        )

    return {
        "id": int(order["id"]),
        "status": str(order["status"]),
        "created_at": order["created_at"],
        "customer": customer,
        "total_paise": order["total_minor"],
        "raw_message": str(order["raw_message"]),
        "language": order["language"],
        "input_type": str(order.get("input_type") or "text"),
        "approved_by": order.get("approved_by"),
        "hold_reason": order.get("hold_reason"),
        "items": items,
    }


def prepare_order_for(
    conn: sqlite3.Connection,
    ctx: ActorContext,
    text: str,
    *,
    customer_key: str | None = None,
    assumed_quantity: int = 1,
    items: list[dict] | None = None,
    input_type: str = "text",
    language: str | None = None,
    embedder=None,
) -> dict:
    """Prepare and persist a draft. This function never commits stock."""
    ctx.require("orders.write")
    if not (text or "").strip() and not items:
        raise InvalidInput("Enter the customer's message.", details={"field": "text"})
    if int(assumed_quantity) < 1:
        raise InvalidInput(
            "The assumed quantity must be at least 1.",
            details={"field": "assumed_quantity"},
        )

    customer = None
    if customer_key:
        customer = customer_use_cases.customer_for_rules(conn, ctx, customer_key)

    return prepare_order(
        text,
        assumed_quantity=int(assumed_quantity),
        items=items,
        customer=customer,
        business={
            "id": ctx.business_id,
            "name": ctx.business_name,
            "type": ctx.business_type,
        },
        conn=conn,
        input_type=input_type,
        actor=ctx.actor,
        language=language,
        embedder=embedder,
    )


def _check_limit(limit: int) -> int:
    value = int(limit)
    if not 1 <= value <= MAX_ORDER_LIMIT:
        raise InvalidInput(
            f"Ask for between 1 and {MAX_ORDER_LIMIT} orders.",
            details={"field": "limit", "min": 1, "max": MAX_ORDER_LIMIT},
        )
    return value


def get_order(conn: sqlite3.Connection, ctx: ActorContext, order_id: int) -> dict:
    ctx.require("orders.read")
    order = repositories.get_order(conn, int(order_id))
    # Another business's order must look absent, not forbidden: the caller has no
    # right to know that an id exists elsewhere.
    if order is None or int(order.get("business_id") or 0) != ctx.business_id:
        raise NotFound(f"Order {order_id} does not exist.", details={"order_id": order_id})
    return _order_view(conn, ctx, order)


def approve_order(
    conn: sqlite3.Connection,
    ctx: ActorContext,
    order_id: int,
    *,
    note: str | None = None,
    idempotency_key: str | None = None,
) -> dict:
    """Commit and verify one order. The caller must pass the business check."""
    ctx.require("orders.approve")
    get_order(conn, ctx, order_id)  # 404 for another business
    try:
        verification = approval.commit(
            conn,
            int(order_id),
            actor=ctx.actor,
            note=note,
            idempotency_key=idempotency_key,
        )
    except approval.ApprovalError as exc:
        raise Conflict(str(exc), code="invalid_state") from exc
    return {
        "verification": asdict(verification),
        "order": get_order(conn, ctx, order_id),
    }


def reject_order(
    conn: sqlite3.Connection,
    ctx: ActorContext,
    order_id: int,
    *,
    note: str | None = None,
) -> dict:
    ctx.require("orders.approve")
    get_order(conn, ctx, order_id)
    try:
        verification = approval.reject(
            conn, int(order_id), actor=ctx.actor, note=note
        )
    except approval.ApprovalError as exc:
        raise Conflict(str(exc), code="invalid_state") from exc
    return {
        "verification": asdict(verification),
        "order": get_order(conn, ctx, order_id),
    }


def cancel_order(
    conn: sqlite3.Connection,
    ctx: ActorContext,
    order_id: int,
    *,
    note: str | None = None,
) -> dict:
    ctx.require("orders.approve")
    get_order(conn, ctx, order_id)
    try:
        verification = approval.cancel(
            conn, int(order_id), actor=ctx.actor, note=note
        )
    except approval.ApprovalError as exc:
        raise Conflict(str(exc), code="invalid_state") from exc
    return {
        "verification": asdict(verification),
        "order": get_order(conn, ctx, order_id),
    }


def list_orders(
    conn: sqlite3.Connection,
    ctx: ActorContext,
    *,
    status: str | None = None,
    limit: int = 50,
) -> list[dict]:
    ctx.require("orders.read")
    value = _check_limit(limit)

    wanted = None
    if status:
        wanted = to_canonical(status.strip().upper())
        if wanted not in STATES:
            raise InvalidInput(
                f"Unknown order status: {status}.",
                details={"field": "status", "allowed": sorted(STATES)},
            )

    # Read a generous window, then filter and slice. SQLite stays the source of
    # truth; M2 moves this filter into SQL when the status index is added.
    rows = repositories.list_orders(conn, ctx.business_id, limit=MAX_ORDER_LIMIT)
    if wanted:
        rows = [row for row in rows if to_canonical(str(row["status"])) == wanted]
    return [_order_view(conn, ctx, row) for row in rows[:value]]
