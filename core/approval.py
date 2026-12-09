"""Verified approval: the only path from AWAITING_APPROVAL to COMPLETED.

One transaction does all of it: state transitions, stock decrement, approval row,
audit rows. After commit the order is re-read in a fresh transaction and compared
with what we intended to write, so "completed" means "confirmed in the database",
not "the function returned".
"""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass, field

from core.state_machine import (
    APPROVED,
    AWAITING_APPROVAL,
    CANCELLED,
    COMPLETED,
    EXECUTING,
    assert_transition,
    to_canonical,
)
from database import repositories


class ApprovalError(RuntimeError):
    """Approval could not be committed; nothing was written."""


@dataclass
class Verification:
    ok: bool
    order_id: int
    status: str
    stock_after: dict[str, int] = field(default_factory=dict)
    audit_id: int | None = None
    verified: bool = False
    message: str = ""
    idempotent_replay: bool = False


def _existing_by_key(conn: sqlite3.Connection, key: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM orders WHERE idempotency_key = ?", (key,)).fetchone()


def commit(
    conn: sqlite3.Connection,
    order_id: int,
    *,
    actor: str = "owner",
    idempotency_key: str | None = None,
    note: str | None = None,
) -> Verification:
    key = idempotency_key or f"order-{order_id}"

    replay = _existing_by_key(conn, key)
    if replay is not None and int(replay["id"]) == order_id and replay["status"] == COMPLETED:
        order = repositories.get_order(conn, order_id) or {}
        return Verification(
            ok=True,
            order_id=order_id,
            status=COMPLETED,
            stock_after={},
            verified=True,
            message="Already committed with this idempotency key; no second write was made.",
            idempotent_replay=True,
        )

    order = repositories.get_order(conn, order_id)
    if order is None:
        raise ApprovalError(f"Order {order_id} does not exist.")

    current = to_canonical(order["status"])
    if current != AWAITING_APPROVAL:
        raise ApprovalError(f"Order {order_id} is {current}; only AWAITING_APPROVAL can be committed.")

    try:
        conn.execute("BEGIN IMMEDIATE")
        # Claim the order inside the transaction. If a second approval of the same
        # order arrives at the same moment, only one conditional UPDATE matches a
        # row; the other raises and rolls back before any stock moves.
        claimed = conn.execute(
            "UPDATE orders SET status = status WHERE id = ? AND status = ?",
            (order_id, order["status"]),
        ).rowcount
        if claimed != 1:
            raise ApprovalError(
                f"Order {order_id} changed state while it was being approved. Reload and retry."
            )

        expected_stock: dict[str, int] = {}
        for item in order["items"]:
            sku = item["product_id"]
            qty = int(item["approved_qty"] or item["requested_qty"] or 0)
            if not sku:
                raise ApprovalError(f"Line '{item['raw_name']}' has no matched product.")
            row = conn.execute(
                "SELECT sku, stock_qty FROM products WHERE id = ?", (sku,)
            ).fetchone()
            if row is None:
                raise ApprovalError(f"Product {sku} is no longer in the catalogue.")
            if row["stock_qty"] < qty:
                raise ApprovalError(
                    f"Insufficient stock for {row['sku']}: {row['stock_qty']} left, "
                    f"{qty} requested."
                )
            expected_stock[row["sku"]] = row["stock_qty"] - qty

        assert_transition(current, APPROVED)
        repositories.update_status(conn, order_id, APPROVED, approved_by=actor, idempotency_key=key)

        assert_transition(APPROVED, EXECUTING)
        repositories.update_status(conn, order_id, EXECUTING)

        for item in order["items"]:
            qty = int(item["approved_qty"] or item["requested_qty"] or 0)
            # The ledger row and the stock change are written together, so every
            # stock figure on screen has a reason and an order id behind it.
            repositories.apply_stock_delta(
                conn,
                order["business_id"],
                int(item["product_id"]),
                -qty,
                reason="sale",
                actor=actor,
                order_id=order_id,
                note=f"order #{order_id}",
            )
            conn.execute(
                "UPDATE order_items SET approved_qty = ?, status = 'COMPLETED' WHERE id = ?",
                (qty, item["id"]),
            )

        conn.execute(
            "INSERT INTO approvals (order_id, user_id, actor, decision, note, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (order_id, None, actor, "approved", note, repositories.now_iso()),
        )
        audit_id = repositories.record_audit(
            conn,
            business_id=order["business_id"],
            actor=actor,
            action="order.approved",
            entity_type="order",
            entity_id=str(order_id),
            details={"idempotency_key": key, "stock_after": expected_stock},
        )

        assert_transition(EXECUTING, COMPLETED)
        repositories.update_status(conn, order_id, COMPLETED)
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    # Verification: re-read from the database, not from memory.
    stored = repositories.get_order(conn, order_id) or {}
    verified = stored.get("status") == COMPLETED
    stock_after: dict[str, int] = {}
    for item in stored.get("items", []):
        row = conn.execute(
            "SELECT sku, stock_qty FROM products WHERE id = ?", (item["product_id"],)
        ).fetchone()
        if row is not None:
            stock_after[row["sku"]] = int(row["stock_qty"])
    verified = verified and stock_after == expected_stock

    if not verified:
        return Verification(
            ok=False,
            order_id=order_id,
            status=str(stored.get("status")),
            stock_after=stock_after,
            audit_id=audit_id,
            verified=False,
            message="Post-commit verification failed: stored order or stock does not match.",
        )

    return Verification(
        ok=True,
        order_id=order_id,
        status=COMPLETED,
        stock_after=stock_after,
        audit_id=audit_id,
        verified=True,
        message="Order committed and verified against the database.",
    )


def reject(
    conn: sqlite3.Connection, order_id: int, *, actor: str = "owner", note: str | None = None
) -> Verification:
    order = repositories.get_order(conn, order_id)
    if order is None:
        raise ApprovalError(f"Order {order_id} does not exist.")

    current = to_canonical(order["status"])
    assert_transition(current, "REJECTED")
    repositories.update_status(conn, order_id, "REJECTED", approved_by=actor)
    conn.execute(
        "INSERT INTO approvals (order_id, user_id, actor, decision, note, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (order_id, None, actor, "rejected", note, repositories.now_iso()),
    )
    repositories.record_audit(
        conn,
        business_id=order["business_id"],
        actor=actor,
        action="order.rejected",
        entity_type="order",
        entity_id=str(order_id),
        details={"note": note},
    )
    conn.commit()
    return Verification(
        ok=True,
        order_id=order_id,
        status="REJECTED",
        verified=True,
        message="Order rejected and recorded.",
    )


def cancel(
    conn: sqlite3.Connection,
    order_id: int,
    *,
    actor: str = "owner",
    note: str | None = None,
) -> Verification:
    """Cancel a completed order and return its stock, verified after commit.

    This is a compensating transaction, not a way back into approval: the order
    ends in CANCELLED, each line is written back to stock with a `cancellation`
    ledger row, and the database is re-read before reporting success.
    """
    order = repositories.get_order(conn, order_id)
    if order is None:
        raise ApprovalError(f"Order {order_id} does not exist.")

    current = to_canonical(order["status"])
    if current != COMPLETED:
        raise ApprovalError(
            f"Order {order_id} is {current}; only a COMPLETED order can be cancelled "
            "and have its stock returned."
        )

    expected_stock: dict[str, int] = {}
    try:
        conn.execute("BEGIN IMMEDIATE")
        claimed = conn.execute(
            "UPDATE orders SET status = status WHERE id = ? AND status = ?",
            (order_id, order["status"]),
        ).rowcount
        if claimed != 1:
            raise ApprovalError(
                f"Order {order_id} changed state while it was being cancelled. Reload and retry."
            )
        assert_transition(current, CANCELLED)
        for item in order["items"]:
            qty = int(item["approved_qty"] or item["requested_qty"] or 0)
            if not item["product_id"] or qty <= 0:
                continue
            result = repositories.apply_stock_delta(
                conn,
                order["business_id"],
                int(item["product_id"]),
                qty,
                reason="cancellation",
                actor=actor,
                order_id=order_id,
                note=note or f"order #{order_id} cancelled",
            )
            expected_stock[result["sku"]] = result["stock"]

        repositories.update_status(conn, order_id, CANCELLED, approved_by=actor)
        conn.execute(
            "INSERT INTO approvals (order_id, user_id, actor, decision, note, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (order_id, None, actor, "cancelled", note, repositories.now_iso()),
        )
        repositories.record_audit(
            conn,
            business_id=order["business_id"],
            actor=actor,
            action="order.cancelled",
            entity_type="order",
            entity_id=str(order_id),
            details={"stock_after": expected_stock, "note": note},
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    stored = repositories.get_order(conn, order_id) or {}
    stock_after: dict[str, int] = {}
    for item in stored.get("items", []):
        if not item["product_id"]:
            continue
        row = conn.execute(
            "SELECT sku, stock_qty FROM products WHERE id = ?", (item["product_id"],)
        ).fetchone()
        if row is not None:
            stock_after[row["sku"]] = int(row["stock_qty"])

    verified = stored.get("status") == CANCELLED and all(
        stock_after.get(sku) == value for sku, value in expected_stock.items()
    )
    return Verification(
        ok=verified,
        order_id=order_id,
        status=str(stored.get("status")),
        stock_after=stock_after,
        verified=verified,
        message=(
            "Order cancelled and stock returned, verified against the database."
            if verified
            else "Cancellation was written but post-commit verification failed."
        ),
    )


def new_idempotency_key() -> str:
    return f"ui-{uuid.uuid4().hex[:12]}"
