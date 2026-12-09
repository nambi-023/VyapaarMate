"""Report reads and CSV exports.

Money in JSON is integer paise. CSV is for a human in a spreadsheet, so amounts
are written in rupees with two decimals and the column names say `_rupees`.
"""

from __future__ import annotations

import csv
import io
import sqlite3

from application.context import ActorContext
from database import repositories


def summary(conn: sqlite3.Connection, ctx: ActorContext) -> dict:
    ctx.require("reports.read")
    totals = repositories.completed_totals(conn, ctx.business_id)
    kpis = repositories.kpis(conn, ctx.business_id)
    exposure = sum(
        int(row["unpaid_minor"])
        for row in repositories.credit_exposure(conn, ctx.business_id)
    )
    return {
        "revenue_paise": int(totals["revenue_minor"]),
        "completed_orders": int(totals["orders"]),
        "units_sold": int(totals["units"]),
        "stock_value_paise": repositories.stock_value_minor(conn, ctx.business_id),
        "credit_outstanding_paise": exposure,
        "orders_total": int(kpis["orders_total"]),
        "orders_pending_approval": int(kpis["pending"]),
        "orders_on_hold": int(kpis["on_hold"]),
    }


def sales_rows(conn: sqlite3.Connection, ctx: ActorContext) -> list[dict]:
    ctx.require("reports.read")
    rows = repositories.sales_by_product(conn, ctx.business_id)
    return [
        {
            "sku": str(row["sku"]),
            "product": str(row["name"]),
            "units": int(row["units"] or 0),
            "revenue_paise": int(row["revenue_minor"] or 0),
        }
        for row in rows
    ]


def sales_csv(conn: sqlite3.Connection, ctx: ActorContext) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["sku", "product", "units", "revenue_rupees"])
    for row in sales_rows(conn, ctx):
        writer.writerow(
            [row["sku"], row["product"], row["units"], round(row["revenue_paise"] / 100, 2)]
        )
    return buffer.getvalue()


def orders_csv(conn: sqlite3.Connection, ctx: ActorContext, orders: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["order_id", "created_at", "status", "customer", "total_rupees", "message", "lines"]
    )
    for order in orders:
        customer = (order.get("customer") or {}).get("name") or "Walk-in"
        writer.writerow(
            [
                order["id"],
                order["created_at"],
                order["status"],
                customer,
                round((order["total_paise"] or 0) / 100, 2),
                order["raw_message"],
                len(order.get("items") or []),
            ]
        )
    return buffer.getvalue()
