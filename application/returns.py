"""Customer returns and wrong-item swaps (M8 W1).

A return is recorded against a completed order. Each line says how many units
came back and whether they are resellable. Resellable units go back to stock;
damaged units are received and written off in the same transaction, so the stock
ledger still tells the whole story.

A wrong-item swap is the same transaction plus a replacement: the returned item
comes back and the replacement leaves stock, both with ledger rows. No money moves
automatically. A cash refund is recorded, not paid; a credit refund reduces the
customer's outstanding balance and writes a negative payment row.

Nothing here can return more than was approved on the order, and two concurrent
returns for the same order serialise on the order row.
"""

from __future__ import annotations

import sqlite3

from application.context import ActorContext
from application.errors import Conflict, InvalidInput, NotFound
from database import repositories
from core.state_machine import COMPLETED

REASONS = frozenset(
    {"customer_changed_mind", "damaged", "expired", "wrong_item", "other"}
)
CONDITIONS = frozenset({"resellable", "damaged"})
REFUND_METHODS = frozenset({"none", "cash", "credit"})


def _view(conn, business_id: int, row: dict) -> dict:
    replacement_sku = None
    if row.get("replacement_product_id"):
        product = repositories.product_by_id(
            conn, business_id, int(row["replacement_product_id"])
        )
        replacement_sku = product["sku"] if product else None
    return {
        "id": int(row["id"]),
        "order_id": int(row["order_id"]),
        "customer_id": row["customer_id"],
        "customer_name": row.get("customer_name"),
        "reason": str(row["reason"]),
        "status": str(row["status"]),
        "refund_method": str(row["refund_method"]),
        "refund_paise": int(row["refund_minor"]),
        "replacement_sku": replacement_sku,
        "replacement_qty": int(row["replacement_qty"]),
        "note": row.get("note"),
        "actor": row.get("actor"),
        "created_at": str(row["created_at"]),
        "items": [
            {
                "order_item_id": int(item["order_item_id"]),
                "sku": item.get("sku"),
                "product_name": item.get("product_name") or item.get("raw_name"),
                "quantity": int(item["quantity"]),
                "condition": str(item["condition"]),
                "unit_price_paise": item.get("unit_price_minor"),
                "line_total_paise": item.get("line_total_minor"),
            }
            for item in row.get("items", [])
        ],
    }


def list_returns(conn, ctx: ActorContext, limit: int = 50) -> list[dict]:
    ctx.require("orders.read")
    return [
        {
            "id": int(row["id"]),
            "order_id": int(row["order_id"]),
            "customer_name": row.get("customer_name"),
            "reason": str(row["reason"]),
            "refund_method": str(row["refund_method"]),
            "refund_paise": int(row["refund_minor"]),
            "note": row.get("note"),
            "created_at": str(row["created_at"]),
        }
        for row in repositories.list_returns(conn, ctx.business_id, limit=limit)
    ]


def get_return(conn, ctx: ActorContext, return_id: int) -> dict:
    ctx.require("orders.read")
    row = repositories.get_return(conn, ctx.business_id, int(return_id))
    if row is None:
        raise NotFound("That return does not exist.", details={"return_id": return_id})
    return _view(conn, ctx.business_id, row)


def record_return(
    conn,
    ctx: ActorContext,
    order_id: int,
    lines: list[dict],
    *,
    reason: str,
    refund_method: str = "none",
    refund_paise: int = 0,
    replacement_sku: str | None = None,
    replacement_qty: int = 0,
    note: str | None = None,
) -> dict:
    ctx.require("returns.write")
    ctx.require("orders.read")

    order = repositories.get_order(conn, int(order_id))
    if order is None or int(order["business_id"]) != ctx.business_id:
        raise NotFound("That order does not exist.", details={"order_id": order_id})
    if order["status"] != COMPLETED:
        raise Conflict(
            f"Order {order_id} is {order['status']}; only a COMPLETED order can take a return.",
            code="order_not_completed",
        )

    if reason not in REASONS:
        raise InvalidInput(
            f"Use one of: {', '.join(sorted(REASONS))}.",
            details={"field": "reason", "allowed": sorted(REASONS)},
        )
    if refund_method not in REFUND_METHODS:
        raise InvalidInput(
            f"Use one of: {', '.join(sorted(REFUND_METHODS))}.",
            details={"field": "refund_method"},
        )
    if not lines:
        raise InvalidInput("Add at least one returned line.", details={"field": "lines"})

    refund = int(refund_paise)
    if refund < 0:
        raise InvalidInput("A refund cannot be negative.", details={"field": "refund_paise"})
    if refund_method == "none" and refund:
        raise InvalidInput(
            "Choose how the refund is handled, or set the refund to zero.",
            details={"field": "refund_method"},
        )
    if refund_method != "none" and refund == 0:
        raise InvalidInput(
            "Enter the refund amount, or use 'none'.",
            details={"field": "refund_paise"},
        )

    items_by_id = {int(item["id"]): item for item in order["items"]}
    clean_lines: list[dict] = []
    for line in lines:
        item_id = int(line.get("order_item_id") or 0)
        quantity = int(line.get("quantity") or 0)
        condition = str(line.get("condition") or "resellable")
        item = items_by_id.get(item_id)
        if item is None:
            raise InvalidInput(
                f"Order line {item_id} is not part of order {order_id}.",
                details={"field": "lines", "order_item_id": item_id},
            )
        if quantity <= 0:
            raise InvalidInput(
                "Each returned line needs a quantity above zero.",
                details={"field": "lines", "order_item_id": item_id},
            )
        if condition not in CONDITIONS:
            raise InvalidInput(
                f"Use one of: {', '.join(sorted(CONDITIONS))}.",
                details={"field": "condition"},
            )
        clean_lines.append(
            {
                "order_item_id": item_id,
                "product_id": item["product_id"],
                "quantity": quantity,
                "condition": condition,
                "unit_price_minor": item.get("unit_price_minor"),
                "line_total_minor": (int(item.get("unit_price_minor") or 0) * quantity),
            }
        )

    replacement = None
    if replacement_sku or replacement_qty:
        if not replacement_sku or int(replacement_qty) <= 0:
            raise InvalidInput(
                "A swap needs a replacement SKU and a quantity above zero.",
                details={"field": "replacement_sku"},
            )
        if reason != "wrong_item":
            raise InvalidInput(
                "A replacement is only recorded for a wrong-item return.",
                details={"field": "reason"},
            )
        replacement = repositories.get_product(
            conn, ctx.business_id, str(replacement_sku).strip().upper()
        )
        if replacement is None:
            raise NotFound(
                f"Replacement SKU {replacement_sku} is not in this catalogue.",
                details={"field": "replacement_sku"},
            )

    customer = None
    if order.get("customer_id"):
        customer = repositories.customer_by_id(
            conn, ctx.business_id, int(order["customer_id"])
        )

    now = repositories.now_iso()
    try:
        conn.execute("BEGIN IMMEDIATE")
        # Serialise two returns of the same order and re-check the quantities
        # inside the transaction.
        locked = conn.execute(
            "UPDATE orders SET status = status WHERE id = ? AND business_id = ?",
            (int(order_id), ctx.business_id),
        ).rowcount
        if locked != 1:
            raise Conflict("The order changed while the return was recorded. Retry.")

        already = repositories.returned_quantities(conn, int(order_id))
        for line in clean_lines:
            approved = int(items_by_id[line["order_item_id"]]["approved_qty"] or 0)
            taken = already.get(line["order_item_id"], 0)
            if line["quantity"] > approved - taken:
                raise InvalidInput(
                    f"Only {approved - taken} unit(s) of order line "
                    f"{line['order_item_id']} can still be returned.",
                    details={
                        "order_item_id": line["order_item_id"],
                        "returnable": approved - taken,
                    },
                )

        if refund_method == "credit":
            if customer is None:
                raise InvalidInput(
                    "A credit refund needs a customer on the order.",
                    details={"field": "refund_method"},
                )
            if refund > int(customer["unpaid_minor"]):
                raise InvalidInput(
                    f"The customer owes ₹{int(customer['unpaid_minor']) / 100:,.2f}; "
                    f"a credit of ₹{refund / 100:,.2f} is more than that.",
                    details={"field": "refund_paise"},
                )

        return_id = repositories.create_return(
            conn,
            business_id=ctx.business_id,
            order_id=int(order_id),
            customer_id=order.get("customer_id"),
            reason=reason,
            status="RECORDED",
            refund_method=refund_method,
            refund_minor=refund,
            replacement_product_id=int(replacement["id"]) if replacement else None,
            replacement_qty=int(replacement_qty) if replacement else 0,
            note=note,
            actor=ctx.actor,
            created_at=now,
            items=clean_lines,
        )

        stock_after: dict[str, int] = {}
        for line in clean_lines:
            if not line["product_id"]:
                continue
            back = repositories.apply_stock_delta(
                conn,
                ctx.business_id,
                int(line["product_id"]),
                line["quantity"],
                reason="return",
                actor=ctx.actor,
                order_id=int(order_id),
                note=f"return #{return_id}",
            )
            stock_after[back["sku"]] = back["stock"]
            if line["condition"] == "damaged":
                written_off = repositories.apply_stock_delta(
                    conn,
                    ctx.business_id,
                    int(line["product_id"]),
                    -line["quantity"],
                    reason="damage",
                    actor=ctx.actor,
                    order_id=int(order_id),
                    note=f"return #{return_id}: damaged, not resellable",
                )
                stock_after[written_off["sku"]] = written_off["stock"]

        if replacement is not None:
            try:
                moved = repositories.apply_stock_delta(
                    conn,
                    ctx.business_id,
                    int(replacement["id"]),
                    -int(replacement_qty),
                    reason="swap_out",
                    actor=ctx.actor,
                    order_id=int(order_id),
                    note=f"return #{return_id}: wrong-item replacement",
                )
            except ValueError as exc:
                raise InvalidInput(
                    str(exc), details={"field": "replacement_qty"}
                ) from exc
            stock_after[moved["sku"]] = moved["stock"]

        if refund_method == "credit" and customer is not None:
            balance = int(customer["unpaid_minor"]) - refund
            conn.execute(
                "UPDATE customers SET unpaid_minor = ? WHERE id = ? AND business_id = ?",
                (balance, int(customer["id"]), ctx.business_id),
            )
            conn.execute(
                """
                INSERT INTO payments
                    (business_id, customer_id, amount_minor, method, reference, actor,
                     balance_after_minor, created_at)
                VALUES (?, ?, ?, 'credit_note', ?, ?, ?, ?)
                """,
                (
                    ctx.business_id,
                    int(customer["id"]),
                    -refund,
                    f"return #{return_id}",
                    ctx.actor,
                    balance,
                    now,
                ),
            )

        repositories.record_audit(
            conn,
            business_id=ctx.business_id,
            actor=ctx.actor,
            action="return.recorded",
            entity_type="order",
            entity_id=str(order_id),
            details={
                "return_id": return_id,
                "reason": reason,
                "refund_method": refund_method,
                "refund_minor": refund,
                "replacement_sku": replacement["sku"] if replacement else None,
                "replacement_qty": int(replacement_qty) if replacement else 0,
                "stock_after": stock_after,
            },
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return get_return(conn, ctx, return_id)
