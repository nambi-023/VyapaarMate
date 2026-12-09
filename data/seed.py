"""Seed the demo business, catalogue, aliases and demo customers.

Idempotent: safe to call on every app start. Everything it creates is labelled
demo data — one business, one owner user, ten catalogue SKUs and three demo
customers. No real business, customer or order is invented.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import config
from services.aliases import load_aliases
from services.customer_service import seed_customers
from services.matching import pack_of


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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


# Demo reorder levels. Only written while the column is still null, so a shop's
# own value is never overwritten by a reseed.
_DEMO_REORDER = {"P007": 36, "P001": 6, "P008": 12, "P010": 10, "P006": 12}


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
    for sku, level in _DEMO_REORDER.items():
        conn.execute(
            "UPDATE products SET reorder_level = ? "
            "WHERE business_id = ? AND sku = ? AND reorder_level IS NULL",
            (level, business_id, sku),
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


def _owner_identity(conn: sqlite3.Connection, business_id: int) -> None:
    """Give the demo owner an email and a membership, never a password.

    The first password is set from the login screen or `python -m auth`, so no
    default credential exists for anyone to guess. Migration 0002 already
    backfills an existing database; this covers a fresh seed.
    """
    row = conn.execute(
        "SELECT id, email FROM users WHERE business_id = ? ORDER BY id LIMIT 1",
        (business_id,),
    ).fetchone()
    if row is None:
        cursor = conn.execute(
            "INSERT INTO users (business_id, name, role, email, is_active, created_at) "
            "VALUES (?, 'Owner', 'owner', 'owner@local', 1, ?)",
            (business_id, _now_iso()),
        )
        user_id = int(cursor.lastrowid)
    else:
        user_id = int(row["id"])
        if not row["email"]:
            conn.execute(
                "UPDATE users SET email = 'owner@local' WHERE id = ?", (user_id,)
            )
    conn.execute(
        """
        INSERT INTO business_memberships
            (user_id, business_id, role, is_default, created_at)
        VALUES (?, ?, 'owner', 1, ?)
        ON CONFLICT (user_id, business_id) DO NOTHING
        """,
        (user_id, business_id, _now_iso()),
    )
    conn.commit()


def ensure_seeded(conn: sqlite3.Connection) -> dict:
    business = _business(conn)
    _products(conn, business["id"])
    _aliases(conn, business["id"])
    seed_customers(conn, business["id"])
    _owner_identity(conn, business["id"])
    return business
