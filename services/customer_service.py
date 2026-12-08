"""Customer records for the demo business.

The customers are fixtures from `data/customers.py` and are labelled "(demo)" in
every screen. Nothing here claims a real customer base.
"""

from __future__ import annotations

import json
import sqlite3

from data.customers import DEMO_CUSTOMERS


def seed_customers(conn: sqlite3.Connection, business_id: int) -> int:
    inserted = 0
    for customer in DEMO_CUSTOMERS:
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO customers
                (business_id, key, name, language, credit_limit_minor, unpaid_minor, prices_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                business_id,
                customer["key"],
                customer["name"],
                customer["language"],
                customer["credit_limit_paise"],
                customer["unpaid_paise"],
                json.dumps(customer["prices_paise"]),
            ),
        )
        inserted += cursor.rowcount
    conn.commit()
    return inserted


def _to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "key": row["key"],
        "name": row["name"],
        "language": row["language"],
        "credit_limit_paise": row["credit_limit_minor"],
        "unpaid_paise": row["unpaid_minor"],
        "prices_paise": json.loads(row["prices_json"] or "{}"),
    }


def list_customers(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM customers ORDER BY name").fetchall()
    return [_to_dict(row) for row in rows]


def find_customer(conn: sqlite3.Connection, key_or_name: str | None) -> dict | None:
    if not key_or_name:
        return None
    row = conn.execute(
        "SELECT * FROM customers WHERE key = ? OR name = ?", (key_or_name, key_or_name)
    ).fetchone()
    return _to_dict(row) if row else None
