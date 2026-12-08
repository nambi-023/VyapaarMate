"""Inventory operations on top of the append-only stock ledger.

The repository moves the stock and writes the ledger row; this module is the
small business-facing layer that names the allowed reasons, so the UI cannot
invent a movement type that no one can interpret later.
"""

from __future__ import annotations

import sqlite3

from database import repositories

REASONS = {
    "restock": "Goods received",
    "adjustment": "Stock correction",
    "damage": "Damaged / expired",
    "return": "Customer return",
}


class InventoryError(ValueError):
    """The requested stock change is not allowed; nothing was written."""


def restock(
    conn: sqlite3.Connection,
    business: dict,
    sku: str,
    quantity: int,
    *,
    actor: str = "owner",
    note: str | None = None,
) -> dict:
    if int(quantity) <= 0:
        raise InventoryError("Enter how many units were received.")
    try:
        return repositories.adjust_stock(
            conn,
            business["id"],
            sku,
            int(quantity),
            reason="restock",
            actor=actor,
            note=note,
        )
    except ValueError as exc:
        raise InventoryError(str(exc)) from exc


def adjust(
    conn: sqlite3.Connection,
    business: dict,
    sku: str,
    delta: int,
    *,
    reason: str = "adjustment",
    actor: str = "owner",
    note: str | None = None,
) -> dict:
    if reason not in REASONS:
        raise InventoryError(f"Unknown stock reason: {reason}")
    if not int(delta):
        raise InventoryError("Enter a non-zero quantity, negative to remove stock.")
    if int(delta) > 0:
        raise InventoryError("Use Goods received for stock coming in.")
    try:
        return repositories.adjust_stock(
            conn,
            business["id"],
            sku,
            int(delta),
            reason=reason,
            actor=actor,
            note=note,
        )
    except ValueError as exc:
        raise InventoryError(str(exc)) from exc


def stock_on_hand(conn: sqlite3.Connection, business_id: int) -> dict[str, int]:
    return {
        row["id"]: int(row["stock"])
        for row in repositories.catalogue_for_matching(conn, business_id)
    }
