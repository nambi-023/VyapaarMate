"""Customer reads. Balances stay integer paise and are business-scoped."""

from __future__ import annotations

import json
import sqlite3

from application.context import ActorContext
from application.errors import InvalidInput, NotFound
from database import repositories


def _view(row: dict) -> dict:
    limit = int(row["credit_limit_minor"])
    unpaid = int(row["unpaid_minor"])
    return {
        "key": str(row["key"]),
        "name": str(row["name"]),
        "language": row["language"],
        "credit_limit_paise": limit,
        "unpaid_paise": unpaid,
        "available_credit_paise": max(0, limit - unpaid),
    }


def _rules_view(row: dict) -> dict:
    """The shape `order_engine` and `services.rules_service` already expect."""
    return {
        "id": int(row["id"]),
        "key": str(row["key"]),
        "name": str(row["name"]),
        "language": row["language"],
        "credit_limit_paise": int(row["credit_limit_minor"]),
        "unpaid_paise": int(row["unpaid_minor"]),
        "prices_paise": json.loads(row["prices_json"] or "{}"),
    }


def list_customers(conn: sqlite3.Connection, ctx: ActorContext) -> list[dict]:
    ctx.require("customers.read")
    return [_view(row) for row in repositories.customer_rows(conn, ctx.business_id)]


def get_customer(conn: sqlite3.Connection, ctx: ActorContext, key: str) -> dict:
    ctx.require("customers.read")
    code = (key or "").strip()
    if not code:
        raise InvalidInput("Enter a customer key.", details={"field": "key"})
    row = repositories.get_customer(conn, ctx.business_id, code)
    if row is None:
        raise NotFound(f"Customer {code} does not exist.", details={"key": code})
    return _view(row)


def customer_for_rules(conn: sqlite3.Connection, ctx: ActorContext, key: str) -> dict:
    """Internal: the customer record `prepare_order` needs, or NotFound."""
    code = (key or "").strip()
    if not code:
        raise InvalidInput("Enter a customer key.", details={"field": "key"})
    row = repositories.get_customer(conn, ctx.business_id, code)
    if row is None:
        raise NotFound(f"Customer {code} does not exist.", details={"key": code})
    return _rules_view(row)
