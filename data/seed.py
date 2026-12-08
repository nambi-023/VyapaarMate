"""Seed the demo business, catalogue, aliases and demo customers.

Idempotent: safe to call on every app start. Everything it creates is labelled
demo data — one business, one owner user, ten catalogue SKUs and three demo
customers. No real business, customer or order is invented.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import config
from services.aliases import load_aliases
from services.customer_service import seed_customers
from services.matching import pack_of


def _business(conn: sqlite3.Connection) -> dict:
    row = conn.execute(
        "SELECT * FROM businesses WHERE name = ?", (config.DEMO_BUSINESS_NAME,)
    ).fetchone()
    if row is None:
        cursor = conn.execute(
            "INSERT INTO businesses (name, type, currency, settings_json) VALUES (?, ?, ?, ?)",
            (config.DEMO_BUSINESS_NAME, config.DEMO_BUSINESS_TYPE, "INR", json.dumps({"demo": True})),
        )
        business_id = int(cursor.lastrowid)
        conn.execute(
            "INSERT INTO users (business_id, name, role) VALUES (?, ?, ?)",
            (business_id, config.DEMO_USER_NAME, "owner"),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM businesses WHERE id = ?", (business_id,)).fetchone()
    return {"id": row["id"], "name": row["name"], "type": row["type"], "currency": row["currency"]}


def _products(conn: sqlite3.Connection, business_id: int) -> None:
    catalogue = json.loads(Path(config.CATALOGUE_PATH).read_text(encoding="utf-8"))
    for product in catalogue:
        pack = pack_of(product["name"])
        conn.execute(
            """
            INSERT INTO products
                (business_id, sku, name, brand, pack_size, unit, price_minor, stock_qty)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (business_id, sku) DO NOTHING
            """,
            (
                business_id,
                product["id"],
                product["name"],
                product["name"].split()[0],
                f"{pack[0]:g}{pack[1]}" if pack else None,
                pack[1] if pack else None,
                int(round(float(product["price"]) * 100)),
                int(product["stock"]),
            ),
        )
    conn.commit()


def _aliases(conn: sqlite3.Connection, business_id: int) -> None:
    aliases = load_aliases()
    for sku, entries in aliases.items():
        row = conn.execute(
            "SELECT id FROM products WHERE business_id = ? AND sku = ?", (business_id, sku)
        ).fetchone()
        if row is None:
            continue
        existing = conn.execute(
            "SELECT COUNT(*) AS c FROM product_aliases WHERE product_id = ?", (row["id"],)
        ).fetchone()["c"]
        if existing:
            continue
        for entry in entries:
            conn.execute(
                "INSERT INTO product_aliases (product_id, alias, language) VALUES (?, ?, ?)",
                (row["id"], entry["alias"], entry.get("language")),
            )
    conn.commit()


def ensure_seeded(conn: sqlite3.Connection) -> dict:
    business = _business(conn)
    _products(conn, business["id"])
    _aliases(conn, business["id"])
    seed_customers(conn, business["id"])
    return business
