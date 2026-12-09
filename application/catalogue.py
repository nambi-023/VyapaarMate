"""Catalogue and stock-ledger reads."""

from __future__ import annotations

import sqlite3

from application.context import ActorContext
from application.errors import InvalidInput, NotFound
from database import repositories

MAX_LEDGER_LIMIT = 200


def _product(row: dict) -> dict:
    return {
        "sku": str(row["sku"]),
        "name": str(row["name"]),
        "brand": row["brand"],
        "pack_size": row["pack_size"],
        "unit": row["unit"],
        "price_paise": int(row["price_minor"]),
        "stock_qty": int(row["stock_qty"]),
        "reorder_level": (
            int(row["reorder_level"])
            if row.get("reorder_level") is not None
            else None
        ),
    }


def list_products(conn: sqlite3.Connection, ctx: ActorContext) -> list[dict]:
    ctx.require("catalogue.read")
    return [_product(row) for row in repositories.catalogue_rows(conn, ctx.business_id)]


def get_product(conn: sqlite3.Connection, ctx: ActorContext, sku: str) -> dict:
    ctx.require("catalogue.read")
    code = (sku or "").strip().upper()
    if not code:
        raise InvalidInput("Enter a SKU.", details={"field": "sku"})
    row = repositories.get_product(conn, ctx.business_id, code)
    if row is None:
        raise NotFound(f"SKU {code} is not in this catalogue.", details={"sku": code})
    return _product(row)


def stock_movements(
    conn: sqlite3.Connection, ctx: ActorContext, *, limit: int = 25
) -> list[dict]:
    ctx.require("catalogue.read")
    if not 1 <= int(limit) <= MAX_LEDGER_LIMIT:
        raise InvalidInput(
            f"Ask for between 1 and {MAX_LEDGER_LIMIT} movements.",
            details={"field": "limit", "min": 1, "max": MAX_LEDGER_LIMIT},
        )
    rows = repositories.list_stock_movements(conn, ctx.business_id, limit=int(limit))
    return [
        {
            "id": int(row["id"]),
            "created_at": row["created_at"],
            "sku": str(row["sku"]),
            "product_name": str(row["name"]),
            "delta": int(row["delta"]),
            "balance_after": int(row["balance_after"]),
            "reason": str(row["reason"]),
            "order_id": row["order_id"],
            "actor": row["actor"],
            "note": row["note"],
        }
        for row in rows
    ]
