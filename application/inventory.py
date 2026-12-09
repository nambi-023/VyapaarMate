"""Stock movement use-case.

Incoming stock must say `restock`; outgoing stock must use one of the ledger
reasons the desk already understands. The actual movement and ledger row stay in
`services.inventory_service`, so the API and the desk cannot diverge.
"""

from __future__ import annotations

import sqlite3

from application.context import ActorContext
from application.errors import InvalidInput
from services import inventory_service


def record_stock_movement(
    conn: sqlite3.Connection,
    ctx: ActorContext,
    sku: str,
    delta: int,
    *,
    reason: str,
    note: str | None = None,
) -> dict:
    ctx.require("stock.write")

    code = (sku or "").strip().upper()
    if not code:
        raise InvalidInput("Enter a SKU.", details={"field": "sku"})
    change = int(delta)
    if change == 0:
        raise InvalidInput("Enter a non-zero quantity.", details={"field": "delta"})
    if reason not in inventory_service.REASONS:
        raise InvalidInput(
            f"Use one of: {', '.join(inventory_service.REASONS)}.",
            details={
                "field": "reason",
                "allowed": sorted(inventory_service.REASONS),
            },
        )

    business = {"id": ctx.business_id}
    try:
        if change > 0:
            if reason != "restock":
                raise InvalidInput(
                    "Stock coming in must use reason 'restock'.",
                    details={"field": "reason", "allowed": ["restock"]},
                )
            result = inventory_service.restock(
                conn, business, code, change, actor=ctx.actor, note=note
            )
        else:
            if reason == "restock":
                raise InvalidInput(
                    "Use a stock-out reason for a negative quantity.",
                    details={"field": "reason"},
                )
            result = inventory_service.adjust(
                conn,
                business,
                code,
                change,
                reason=reason,
                actor=ctx.actor,
                note=note,
            )
    except inventory_service.InventoryError as exc:
        raise InvalidInput(str(exc), details={"sku": code}) from exc

    return {
        "sku": result["sku"],
        "name": result["name"],
        "delta": result["delta"],
        "stock": result["stock"],
    }
