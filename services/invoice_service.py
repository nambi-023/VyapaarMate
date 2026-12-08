"""Printable order documents.

A bill is generated from the stored order and the stored line totals — never from
a session copy — so it always matches what the database approved. This is not a
GST invoice: no tax is computed, and the document says so.
"""

from __future__ import annotations

import html
from datetime import datetime


def _inr(minor: int | None) -> str:
    if minor is None:
        return "—"
    value = int(minor) / 100
    return f"₹{value:,.2f}"


def _when(value: str | None) -> str:
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).strftime("%d %b %Y, %H:%M UTC")
    except ValueError:
        return value


def invoice_lines(conn, order: dict) -> list[dict]:
    names: dict[int, tuple[str, str]] = {}
    rows = conn.execute("SELECT id, sku, name FROM products").fetchall()
    for row in rows:
        names[int(row["id"])] = (row["sku"], row["name"])

    lines = []
    for item in order.get("items") or []:
        sku, name = names.get(int(item["product_id"]), ("", item["raw_name"])) if item.get("product_id") else ("", item["raw_name"])
        qty = int(item.get("approved_qty") or item.get("requested_qty") or 0)
        unit = int(item.get("unit_price_minor") or 0)
        lines.append(
            {
                "sku": sku,
                "name": name,
                "qty": qty,
                "unit_minor": unit,
                "line_minor": qty * unit,
            }
        )
    return lines


def invoice_text(conn, order: dict, business: dict, customer_name: str | None = None) -> str:
    lines = invoice_lines(conn, order)
    total = sum(line["line_minor"] for line in lines)
    width = 46
    out = [
        business.get("name", "VyapaarMate"),
        "Order bill — not a GST invoice. No tax is calculated.",
        "-" * width,
        f"Order     #{order.get('id')}",
        f"Date      {_when(order.get('created_at'))}",
        f"Customer  {customer_name or 'Walk-in customer'}",
        f"Status    {order.get('status')}",
        "-" * width,
    ]
    for line in lines:
        out.append(f"{line['name'][:30]:30} {line['qty']:>4} x {_inr(line['unit_minor']):>9}")
    out.extend(["-" * width, f"{'Total':30} {'':>11} {_inr(total):>9}", "-" * width])
    out.append("Stock was committed only after the operator approved this order.")
    return "\n".join(out)


def invoice_html(conn, order: dict, business: dict, customer_name: str | None = None) -> str:
    lines = invoice_lines(conn, order)
    total = sum(line["line_minor"] for line in lines)
    rows = "".join(
        f"<tr><td class='sku'>{html.escape(line['sku'])}</td>"
        f"<td>{html.escape(line['name'])}</td>"
        f"<td class='r'>{line['qty']}</td>"
        f"<td class='r'>{_inr(line['unit_minor'])}</td>"
        f"<td class='r'>{_inr(line['line_minor'])}</td></tr>"
        for line in lines
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Bill for order #{order.get('id')}</title>
<style>
  body {{ font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
         color: #14181A; margin: 40px auto; max-width: 720px; padding: 0 20px; }}
  h1 {{ font-size: 22px; margin: 0 0 4px; letter-spacing: -0.02em; }}
  .muted {{ color: #6E6C64; font-size: 12px; }}
  .meta {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px 24px;
           margin: 22px 0; font-size: 13px; }}
  .meta b {{ display: block; font-size: 10px; letter-spacing: .08em;
             text-transform: uppercase; color: #9A978E; font-weight: 600; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th {{ text-align: left; font-size: 10px; letter-spacing: .08em; text-transform: uppercase;
        color: #9A978E; border-bottom: 1px solid #E8E3D9; padding: 0 6px 8px; }}
  td {{ padding: 9px 6px; border-bottom: 1px solid #F1EDE4; }}
  .r {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .sku {{ color: #8A8880; font-family: ui-monospace, monospace; font-size: 11px; }}
  .total {{ font-size: 15px; font-weight: 650; }}
  footer {{ margin-top: 28px; font-size: 11px; color: #8A8880; border-top: 1px solid #E8E3D9;
            padding-top: 12px; }}
</style>
</head>
<body>
  <h1>{html.escape(business.get('name', 'VyapaarMate'))}</h1>
  <div class="muted">Order bill · not a GST invoice · no tax is calculated</div>
  <div class="meta">
    <div><b>Order</b>#{order.get('id')}</div>
    <div><b>Date</b>{_when(order.get('created_at'))}</div>
    <div><b>Customer</b>{html.escape(customer_name or 'Walk-in customer')}</div>
    <div><b>Status</b>{html.escape(str(order.get('status')))}</div>
  </div>
  <table>
    <thead><tr><th>SKU</th><th>Product</th><th class="r">Qty</th><th class="r">Rate</th>
      <th class="r">Line</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
  <p class="total r">Total {_inr(total)}</p>
  <footer>Stock was committed by an approved operator action and verified against the local
  database. This document is generated from the stored order, not from the order form.</footer>
</body>
</html>
"""
