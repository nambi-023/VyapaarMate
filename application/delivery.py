"""Dispatch, proof of delivery, partial delivery and COD (M8 W1).

A delivery covers a chosen set of order lines and quantities. When it is marked
`DELIVERED`, those quantities count as delivered; the rest of the order is a
backorder. Nothing here moves stock: stock left when the order was approved. This
records where the goods went and who took them.

COD is recorded, not collected by the software. A delivery can say how much was
expected and how much the driver actually took; no payment row and no customer
balance changes automatically.
"""

from __future__ import annotations

from application.context import ActorContext
from application.errors import Conflict, InvalidInput, NotFound
from core.state_machine import COMPLETED
from database import repositories

STATUSES = frozenset({"PENDING", "DISPATCHED", "DELIVERED", "FAILED", "CANCELLED"})
ALLOWED = {
    "PENDING": {"DISPATCHED", "DELIVERED", "FAILED", "CANCELLED"},
    "DISPATCHED": {"DELIVERED", "FAILED"},
    "FAILED": {"DISPATCHED", "CANCELLED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}


def _view(row: dict) -> dict:
    return {
        "id": int(row["id"]),
        "order_id": int(row["order_id"]),
        "status": str(row["status"]),
        "courier": row.get("courier"),
        "route": row.get("route"),
        "tracking_no": row.get("tracking_no"),
        "pod_name": row.get("pod_name"),
        "pod_note": row.get("pod_note"),
        "cod_amount_paise": int(row["cod_amount_minor"]),
        "cod_collected_paise": int(row["cod_collected_minor"]),
        "cod_collected_at": row.get("cod_collected_at"),
        "dispatched_at": row.get("dispatched_at"),
        "delivered_at": row.get("delivered_at"),
        "failed_at": row.get("failed_at"),
        "created_by": row.get("created_by"),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
        "order_status": row.get("order_status"),
        "order_total_paise": row.get("order_total_minor"),
        "items": [
            {
                "order_item_id": int(item["order_item_id"]),
                "sku": item.get("sku"),
                "product_name": item.get("product_name") or item.get("raw_name"),
                "quantity": int(item["quantity"]),
            }
            for item in row.get("items", [])
        ],
        "events": [
            {
                "status": str(event["status"]),
                "note": event.get("note"),
                "actor": event.get("actor"),
                "created_at": str(event["created_at"]),
            }
            for event in row.get("events", [])
        ],
    }


def list_deliveries(conn, ctx: ActorContext, limit: int = 50) -> list[dict]:
    ctx.require("orders.read")
    return [
        {
            "id": int(row["id"]),
            "order_id": int(row["order_id"]),
            "status": str(row["status"]),
            "courier": row.get("courier"),
            "route": row.get("route"),
            "pod_name": row.get("pod_name"),
            "cod_amount_paise": int(row["cod_amount_minor"]),
            "cod_collected_paise": int(row["cod_collected_minor"]),
            "delivered_at": row.get("delivered_at"),
            "created_at": str(row["created_at"]),
        }
        for row in repositories.list_deliveries(conn, ctx.business_id, limit=limit)
    ]


def get_delivery(conn, ctx: ActorContext, delivery_id: int) -> dict:
    ctx.require("orders.read")
    row = repositories.get_delivery(conn, ctx.business_id, int(delivery_id))
    if row is None:
        raise NotFound(
            "That delivery does not exist.", details={"delivery_id": delivery_id}
        )
    return _view(row)


def delivery_summary(conn, ctx: ActorContext, order_id: int) -> dict:
    """Per line: ordered, delivered, promised, returned and still to deliver."""
    ctx.require("orders.read")
    order = repositories.get_order(conn, int(order_id))
    if order is None or int(order["business_id"]) != ctx.business_id:
        raise NotFound("That order does not exist.", details={"order_id": order_id})

    delivered = repositories.delivered_quantities(conn, int(order_id))
    promised = repositories.dispatched_quantities(conn, int(order_id))
    returned = repositories.returned_quantities(conn, int(order_id))
    skus = repositories.product_sku_map(conn, ctx.business_id)

    lines = []
    for item in order["items"]:
        item_id = int(item["id"])
        approved = int(item["approved_qty"] or item["requested_qty"] or 0)
        done = delivered.get(item_id, 0)
        open_qty = promised.get(item_id, 0)
        back = returned.get(item_id, 0)
        remaining = max(0, approved - done - back)
        lines.append(
            {
                "order_item_id": item_id,
                "sku": skus.get(int(item["product_id"])) if item["product_id"] else None,
                "product_name": item["raw_name"],
                "ordered_qty": approved,
                "delivered_qty": done,
                "dispatched_qty": open_qty,
                "returned_qty": back,
                "remaining_qty": remaining,
            }
        )
    return {
        "order_id": int(order_id),
        "order_status": str(order["status"]),
        "lines": lines,
        "has_backorder": any(line["remaining_qty"] > 0 for line in lines),
    }


def create_delivery(
    conn,
    ctx: ActorContext,
    order_id: int,
    *,
    courier: str | None = None,
    route: str | None = None,
    tracking_no: str | None = None,
    cod_amount_paise: int = 0,
    lines: list[dict] | None = None,
    note: str | None = None,
) -> dict:
    ctx.require("delivery.write")
    ctx.require("orders.read")

    order = repositories.get_order(conn, int(order_id))
    if order is None or int(order["business_id"]) != ctx.business_id:
        raise NotFound("That order does not exist.", details={"order_id": order_id})
    if order["status"] != COMPLETED:
        raise Conflict(
            f"Order {order_id} is {order['status']}; only a COMPLETED order can be delivered.",
            code="order_not_completed",
        )

    cod = int(cod_amount_paise)
    total = int(order["total_minor"] or 0)
    if cod < 0 or cod > total:
        raise InvalidInput(
            "The COD amount must be between zero and the order total.",
            details={"field": "cod_amount_paise", "order_total_paise": total},
        )

    delivered = repositories.delivered_quantities(conn, int(order_id))
    promised = repositories.dispatched_quantities(conn, int(order_id))
    returned = repositories.returned_quantities(conn, int(order_id))
    items_by_id = {int(item["id"]): item for item in order["items"]}

    requested = lines
    if requested is None:
        requested = []
        for item in order["items"]:
            item_id = int(item["id"])
            approved = int(item["approved_qty"] or item["requested_qty"] or 0)
            free = approved - delivered.get(item_id, 0) - promised.get(item_id, 0) - returned.get(item_id, 0)
            if free > 0:
                requested.append({"order_item_id": item_id, "quantity": free})

    clean: list[dict] = []
    for line in requested:
        item_id = int(line.get("order_item_id") or 0)
        quantity = int(line.get("quantity") or 0)
        item = items_by_id.get(item_id)
        if item is None:
            raise InvalidInput(
                f"Order line {item_id} is not part of order {order_id}.",
                details={"field": "lines", "order_item_id": item_id},
            )
        approved = int(item["approved_qty"] or item["requested_qty"] or 0)
        free = (
            approved
            - delivered.get(item_id, 0)
            - promised.get(item_id, 0)
            - returned.get(item_id, 0)
        )
        if quantity <= 0:
            raise InvalidInput(
                "Each delivery line needs a quantity above zero.",
                details={"field": "lines", "order_item_id": item_id},
            )
        if quantity > free:
            raise InvalidInput(
                f"Only {max(0, free)} unit(s) of order line {item_id} are still free to dispatch.",
                details={"order_item_id": item_id, "available": max(0, free)},
            )
        clean.append({"order_item_id": item_id, "quantity": quantity})

    if not clean:
        raise Conflict(
            "Every line on this order is already delivered, promised or returned.",
            code="nothing_left_to_deliver",
        )

    now = repositories.now_iso()
    try:
        conn.execute("BEGIN IMMEDIATE")
        # Claim the order row so two dispatch screens cannot promise the same units.
        locked = conn.execute(
            "UPDATE orders SET status = status WHERE id = ? AND business_id = ?",
            (int(order_id), ctx.business_id),
        ).rowcount
        if locked != 1:
            raise Conflict("The order changed while the delivery was created. Retry.")
        # Re-read inside the transaction: the check above happened outside it.
        promised_now = repositories.dispatched_quantities(conn, int(order_id))
        delivered_now = repositories.delivered_quantities(conn, int(order_id))
        returned_now = repositories.returned_quantities(conn, int(order_id))
        for line in clean:
            approved = int(
                items_by_id[line["order_item_id"]]["approved_qty"]
                or items_by_id[line["order_item_id"]]["requested_qty"]
                or 0
            )
            free = (
                approved
                - delivered_now.get(line["order_item_id"], 0)
                - promised_now.get(line["order_item_id"], 0)
                - returned_now.get(line["order_item_id"], 0)
            )
            if line["quantity"] > free:
                raise Conflict(
                    f"Order line {line['order_item_id']} changed; only {max(0, free)} "
                    "unit(s) are still free.",
                    code="delivery_conflict",
                )

        delivery_id = repositories.create_delivery(
            conn,
            business_id=ctx.business_id,
            order_id=int(order_id),
            status="PENDING",
            courier=(courier or "").strip() or None,
            route=(route or "").strip() or None,
            tracking_no=(tracking_no or "").strip() or None,
            cod_amount_minor=cod,
            created_by=ctx.actor,
            created_at=now,
            items=clean,
        )
        repositories.add_delivery_event(
            conn,
            delivery_id,
            status="PENDING",
            note=note or "delivery created",
            actor=ctx.actor,
            created_at=now,
        )
        repositories.record_audit(
            conn,
            business_id=ctx.business_id,
            actor=ctx.actor,
            action="delivery.created",
            entity_type="order",
            entity_id=str(order_id),
            details={"delivery_id": delivery_id, "cod_minor": cod, "items": clean},
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return get_delivery(conn, ctx, delivery_id)


def update_delivery(
    conn,
    ctx: ActorContext,
    delivery_id: int,
    status: str,
    *,
    pod_name: str | None = None,
    pod_note: str | None = None,
    cod_collected_paise: int | None = None,
    note: str | None = None,
) -> dict:
    ctx.require("delivery.write")
    ctx.require("orders.read")

    status = (status or "").strip().upper()
    if status not in STATUSES:
        raise InvalidInput(
            f"Use one of: {', '.join(sorted(STATUSES))}.",
            details={"field": "status", "allowed": sorted(STATUSES)},
        )

    row = repositories.get_delivery(conn, ctx.business_id, int(delivery_id))
    if row is None:
        raise NotFound(
            "That delivery does not exist.", details={"delivery_id": delivery_id}
        )
    current = str(row["status"])
    if status not in ALLOWED[current]:
        raise Conflict(
            f"A delivery cannot move from {current} to {status}.",
            code="invalid_delivery_transition",
            details={"from": current, "allowed": sorted(ALLOWED[current])},
        )

    now = repositories.now_iso()
    fields: dict = {"status": status, "updated_at": now}

    if status == "DELIVERED":
        name = (pod_name or "").strip()
        if not name:
            raise InvalidInput(
                "Record who received the goods (proof of delivery).",
                details={"field": "pod_name"},
            )
        fields["pod_name"] = name
        fields["pod_note"] = (pod_note or "").strip() or None
        fields["delivered_at"] = now
        expected = int(row["cod_amount_minor"])
        collected = expected if cod_collected_paise is None else int(cod_collected_paise)
        if collected < 0 or collected > expected:
            raise InvalidInput(
                f"COD collected must be between zero and ₹{expected / 100:,.2f}.",
                details={"field": "cod_collected_paise", "cod_expected_paise": expected},
            )
        fields["cod_collected_minor"] = collected
        if collected:
            fields["cod_collected_at"] = now
    elif status == "DISPATCHED":
        fields["dispatched_at"] = now
        if pod_name:
            fields["pod_name"] = pod_name.strip()
    elif status == "FAILED":
        fields["failed_at"] = now
        fields["pod_note"] = (pod_note or note or "").strip() or None

    try:
        conn.execute("BEGIN IMMEDIATE")
        claimed = conn.execute(
            "UPDATE deliveries SET status = status WHERE id = ? AND business_id = ? AND status = ?",
            (int(delivery_id), ctx.business_id, current),
        ).rowcount
        if claimed != 1:
            raise Conflict(
                "The delivery changed state while it was updated. Reload and retry.",
                code="delivery_conflict",
            )
        repositories.update_delivery(conn, int(delivery_id), **fields)
        repositories.add_delivery_event(
            conn,
            int(delivery_id),
            status=status,
            note=note or pod_note or (f"proof: {fields.get('pod_name')}" if pod_name else None),
            actor=ctx.actor,
            created_at=now,
        )
        repositories.record_audit(
            conn,
            business_id=ctx.business_id,
            actor=ctx.actor,
            action="delivery.status_changed",
            entity_type="delivery",
            entity_id=str(delivery_id),
            details={
                "from": current,
                "to": status,
                "pod_name": fields.get("pod_name"),
                "cod_collected_minor": fields.get("cod_collected_minor"),
            },
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return get_delivery(conn, ctx, delivery_id)
