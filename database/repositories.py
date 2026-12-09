"""Repository functions. Every query is scoped to a business."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ----------------------------------------------------------------------- products


def upsert_product(
    conn: sqlite3.Connection,
    business_id: int,
    *,
    sku: str,
    name: str,
    price_minor: int,
    stock_qty: int,
    brand: str | None = None,
    pack_size: str | None = None,
    unit: str | None = None,
) -> int:
    conn.execute(
        """
        INSERT INTO products (business_id, sku, name, brand, pack_size, unit, price_minor, stock_qty)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (business_id, sku) DO UPDATE SET
            name = excluded.name,
            price_minor = excluded.price_minor
        """,
        (business_id, sku, name, brand, pack_size, unit, price_minor, stock_qty),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id FROM products WHERE business_id = ? AND sku = ?", (business_id, sku)
    ).fetchone()
    return int(row["id"]) if row else 0


def list_products(conn: sqlite3.Connection, business_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM products WHERE business_id = ? ORDER BY sku", (business_id,)
    ).fetchall()
    return [
        {
            "id": row["sku"],
            "row_id": row["id"],
            "name": row["name"],
            "price": row["price_minor"] / 100,
            "price_paise": row["price_minor"],
            "stock": row["stock_qty"],
        }
        for row in rows
    ]


def product_id_for(conn: sqlite3.Connection, business_id: int, sku: str) -> int | None:
    row = conn.execute(
        "SELECT id FROM products WHERE business_id = ? AND sku = ?", (business_id, sku)
    ).fetchone()
    return int(row["id"]) if row else None


def catalogue_for_matching(conn: sqlite3.Connection, business_id: int) -> list[dict]:
    """The catalogue the matcher must use: names, prices and *live* stock from SQLite.

    Reading stock from products.json meant a second order in the same session was
    matched against pre-approval stock. Everything now comes from the database.
    """
    rows = conn.execute(
        "SELECT sku, name, price_minor, stock_qty FROM products "
        "WHERE business_id = ? ORDER BY sku",
        (business_id,),
    ).fetchall()
    return [
        {
            "id": row["sku"],
            "name": row["name"],
            "price": int(row["price_minor"]) / 100,
            "stock": int(row["stock_qty"]),
        }
        for row in rows
    ]


def create_product(
    conn: sqlite3.Connection,
    business_id: int,
    *,
    sku: str,
    name: str,
    price_minor: int,
    stock_qty: int,
    brand: str | None = None,
    pack_size: str | None = None,
    unit: str | None = None,
    actor: str = "owner",
) -> int:
    if price_minor <= 0:
        raise ValueError("Price must be greater than zero.")
    if stock_qty < 0:
        raise ValueError("Opening stock cannot be negative.")
    if product_id_for(conn, business_id, sku) is not None:
        raise ValueError(f"SKU {sku} already exists in this catalogue.")
    cursor = conn.execute(
        """
        INSERT INTO products (business_id, sku, name, brand, pack_size, unit, price_minor, stock_qty)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (business_id, sku, name, brand, pack_size, unit, price_minor, stock_qty),
    )
    row_id = int(cursor.lastrowid)
    if stock_qty:
        conn.execute(
            """INSERT INTO stock_movements
                 (business_id, product_id, delta, balance_after, reason, actor, note, created_at)
               VALUES (?, ?, ?, ?, 'opening', ?, ?, ?)""",
            (business_id, row_id, stock_qty, stock_qty, actor, "opening stock", now_iso()),
        )
    record_audit(
        conn,
        business_id=business_id,
        actor=actor,
        action="product.created",
        entity_type="product",
        entity_id=sku,
        details={"name": name, "price_minor": price_minor, "stock_qty": stock_qty},
    )
    conn.commit()
    return row_id


def set_product_price(
    conn: sqlite3.Connection,
    business_id: int,
    sku: str,
    price_minor: int,
    *,
    actor: str = "owner",
) -> dict:
    if price_minor <= 0:
        raise ValueError("Price must be greater than zero.")
    row = conn.execute(
        "SELECT id, sku, name, price_minor FROM products WHERE business_id = ? AND sku = ?",
        (business_id, sku),
    ).fetchone()
    if row is None:
        raise ValueError(f"SKU {sku} is not in this catalogue.")
    previous = int(row["price_minor"])
    conn.execute("UPDATE products SET price_minor = ? WHERE id = ?", (price_minor, row["id"]))
    record_audit(
        conn,
        business_id=business_id,
        actor=actor,
        action="product.price_changed",
        entity_type="product",
        entity_id=sku,
        details={"from_minor": previous, "to_minor": price_minor},
    )
    conn.commit()
    return {"sku": sku, "name": row["name"], "price_minor": price_minor, "previous_minor": previous}


# ------------------------------------------------------------------ stock ledger


def apply_stock_delta(
    conn: sqlite3.Connection,
    business_id: int,
    product_row_id: int,
    delta: int,
    *,
    reason: str,
    actor: str = "owner",
    note: str | None = None,
    order_id: int | None = None,
) -> dict:
    """Move stock and write the ledger row. Caller owns the transaction.

    The stock change is one conditional UPDATE ... RETURNING, not a read then a
    write. Two approvals that race therefore cannot both take the last unit: the
    losing UPDATE matches no row and the caller gets an error. This works on both
    SQLite (3.35+) and PostgreSQL without a separate lock.
    """
    before = conn.execute(
        "SELECT sku, name, stock_qty FROM products WHERE id = ? AND business_id = ?",
        (product_row_id, business_id),
    ).fetchone()
    if before is None:
        raise ValueError(f"Product {product_row_id} is not in this catalogue.")

    balance = before["stock_qty"] + int(delta)
    if balance < 0:
        raise ValueError(
            f"Cannot remove {-int(delta)} units of {before['sku']}: only "
            f"{before['stock_qty']} in stock."
        )

    row = conn.execute(
        """
        UPDATE products SET stock_qty = stock_qty + ?
         WHERE id = ? AND business_id = ? AND stock_qty + ? >= 0
        RETURNING sku, name, stock_qty
        """,
        (int(delta), product_row_id, business_id, int(delta)),
    ).fetchone()
    if row is None:
        raise ValueError(
            f"Cannot remove {-int(delta)} units of {before['sku']}: only "
            f"{before['stock_qty']} in stock."
        )
    balance = int(row["stock_qty"])
    conn.execute(
        """INSERT INTO stock_movements
             (business_id, product_id, delta, balance_after, reason, order_id, actor, note, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            business_id,
            product_row_id,
            int(delta),
            balance,
            reason,
            order_id,
            actor,
            note,
            now_iso(),
        ),
    )
    return {"sku": row["sku"], "name": row["name"], "delta": int(delta), "stock": balance}


def adjust_stock(
    conn: sqlite3.Connection,
    business_id: int,
    sku: str,
    delta: int,
    *,
    reason: str = "adjustment",
    actor: str = "owner",
    note: str | None = None,
) -> dict:
    if not delta:
        raise ValueError("Enter a non-zero quantity.")
    row = conn.execute(
        "SELECT id FROM products WHERE business_id = ? AND sku = ?", (business_id, sku)
    ).fetchone()
    if row is None:
        raise ValueError(f"SKU {sku} is not in this catalogue.")
    try:
        conn.execute("BEGIN IMMEDIATE")
        result = apply_stock_delta(
            conn,
            business_id,
            int(row["id"]),
            int(delta),
            reason=reason,
            actor=actor,
            note=note,
        )
        record_audit(
            conn,
            business_id=business_id,
            actor=actor,
            action="stock.adjusted",
            entity_type="product",
            entity_id=sku,
            details={"delta": int(delta), "reason": reason, "stock_after": result["stock"], "note": note},
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return result


def list_stock_movements(
    conn: sqlite3.Connection, business_id: int, limit: int = 25
) -> list[dict]:
    rows = conn.execute(
        """
        SELECT m.*, p.sku, p.name
        FROM stock_movements m JOIN products p ON p.id = m.product_id
        WHERE m.business_id = ? ORDER BY m.id DESC LIMIT ?
        """,
        (business_id, limit),
    ).fetchall()
    return [dict(row) for row in rows]


# --------------------------------------------------------------------- payments


def record_payment(
    conn: sqlite3.Connection,
    business_id: int,
    customer_key: str,
    amount_minor: int,
    *,
    method: str = "cash",
    reference: str | None = None,
    actor: str = "owner",
) -> dict:
    """Apply a payment to a customer's outstanding balance.

    Overpayment is refused rather than silently stored as a credit balance, because
    this build has no credit-note concept. A correction is a negative payment.
    """
    if amount_minor == 0:
        raise ValueError("Enter a non-zero payment amount.")
    row = conn.execute(
        "SELECT id, name, unpaid_minor FROM customers WHERE business_id = ? AND key = ?",
        (business_id, customer_key),
    ).fetchone()
    if row is None:
        raise ValueError(f"Customer {customer_key} does not exist.")

    unpaid = int(row["unpaid_minor"])
    balance = unpaid - int(amount_minor)
    if balance < 0:
        raise ValueError(
            f"Payment ₹{amount_minor / 100:,.2f} is more than the ₹{unpaid / 100:,.2f} "
            "outstanding. Record at most the outstanding amount."
        )

    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE customers SET unpaid_minor = ? WHERE id = ?", (balance, row["id"])
        )
        cursor = conn.execute(
            """INSERT INTO payments
                 (business_id, customer_id, amount_minor, method, reference, actor,
                  balance_after_minor, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                business_id,
                row["id"],
                int(amount_minor),
                method,
                reference,
                actor,
                balance,
                now_iso(),
            ),
        )
        record_audit(
            conn,
            business_id=business_id,
            actor=actor,
            action="payment.recorded",
            entity_type="customer",
            entity_id=customer_key,
            details={"amount_minor": int(amount_minor), "balance_after_minor": balance, "method": method},
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {
        "payment_id": int(cursor.lastrowid),
        "customer": row["name"],
        "amount_minor": int(amount_minor),
        "balance_after_minor": balance,
    }


def list_payments(conn: sqlite3.Connection, business_id: int, limit: int = 20) -> list[dict]:
    rows = conn.execute(
        """
        SELECT pay.*, c.name AS customer_name, c.key AS customer_key
        FROM payments pay JOIN customers c ON c.id = pay.customer_id
        WHERE pay.business_id = ? ORDER BY pay.id DESC LIMIT ?
        """,
        (business_id, limit),
    ).fetchall()
    return [dict(row) for row in rows]


# --------------------------------------------------------------------- customers


def save_customer(
    conn: sqlite3.Connection,
    business_id: int,
    *,
    key: str,
    name: str,
    language: str | None = None,
    credit_limit_minor: int = 0,
    actor: str = "owner",
) -> dict:
    if not key.strip() or not name.strip():
        raise ValueError("Customer key and name are required.")
    if credit_limit_minor < 0:
        raise ValueError("Credit limit cannot be negative.")
    conn.execute(
        """
        INSERT INTO customers (business_id, key, name, language, credit_limit_minor, unpaid_minor, prices_json)
        VALUES (?, ?, ?, ?, ?, 0, '{}')
        ON CONFLICT (business_id, key) DO UPDATE SET
            name = excluded.name,
            language = excluded.language,
            credit_limit_minor = excluded.credit_limit_minor
        """,
        (business_id, key.strip(), name.strip(), language or None, int(credit_limit_minor)),
    )
    record_audit(
        conn,
        business_id=business_id,
        actor=actor,
        action="customer.saved",
        entity_type="customer",
        entity_id=key.strip(),
        details={"name": name.strip(), "credit_limit_minor": int(credit_limit_minor)},
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM customers WHERE business_id = ? AND key = ?", (business_id, key.strip())
    ).fetchone()
    return dict(row) if row else {}


# ------------------------------------------------------------------------ aliases


def aliases_from_db(conn: sqlite3.Connection, business_id: int) -> dict[str, list[dict]]:
    rows = conn.execute(
        """
        SELECT p.sku, a.alias, a.language
        FROM product_aliases a JOIN products p ON p.id = a.product_id
        WHERE p.business_id = ? ORDER BY a.id
        """,
        (business_id,),
    ).fetchall()
    aliases: dict[str, list[dict]] = {}
    for row in rows:
        aliases.setdefault(row["sku"], []).append(
            {"alias": row["alias"], "language": row["language"]}
        )
    return aliases


def save_alias(
    conn: sqlite3.Connection,
    business_id: int,
    sku: str,
    alias: str,
    *,
    language: str | None = None,
    actor: str = "owner",
) -> dict:
    alias = " ".join((alias or "").strip().lower().split())
    if len(alias) < 2:
        raise ValueError("An alias needs at least two characters.")
    row = conn.execute(
        "SELECT id FROM products WHERE business_id = ? AND sku = ?", (business_id, sku)
    ).fetchone()
    if row is None:
        raise ValueError(f"SKU {sku} is not in this catalogue.")
    existing = conn.execute(
        "SELECT id FROM product_aliases WHERE product_id = ? AND lower(alias) = ?",
        (row["id"], alias),
    ).fetchone()
    if existing is not None:
        raise ValueError(f"'{alias}' is already taught for {sku}.")
    conn.execute(
        "INSERT INTO product_aliases (product_id, alias, language) VALUES (?, ?, ?)",
        (row["id"], alias, language),
    )
    record_audit(
        conn,
        business_id=business_id,
        actor=actor,
        action="alias.saved",
        entity_type="product",
        entity_id=sku,
        details={"alias": alias, "language": language},
    )
    conn.commit()
    return {"sku": sku, "alias": alias}


# ------------------------------------------------------------------------- orders


def create_order(
    conn: sqlite3.Connection,
    *,
    business_id: int,
    customer_id: int | None,
    raw_message: str,
    language: str,
    lines: list[dict],
    status: str,
    total_minor: int | None,
    hold_reason: str | None = None,
    input_type: str = "text",
) -> int:
    cursor = conn.execute(
        """
        INSERT INTO orders
            (business_id, customer_id, status, total_minor, raw_message, language,
             input_type, created_at, hold_reason)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            business_id,
            customer_id,
            status,
            total_minor,
            raw_message,
            language,
            input_type,
            now_iso(),
            hold_reason,
        ),
    )
    order_id = int(cursor.lastrowid)

    for line in lines:
        sku = line.get("product_id")
        conn.execute(
            """
            INSERT INTO order_items
                (order_id, product_id, raw_name, requested_qty, approved_qty,
                 unit_price_minor, match_score, match_label, line_total_minor, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                product_id_for(conn, business_id, sku) if sku else None,
                line.get("product_phrase") or line.get("raw") or "",
                int(line.get("quantity") or 0),
                None,
                line.get("unit_price_paise"),
                line.get("score"),
                line.get("label"),
                line.get("line_total_paise"),
                line.get("status"),
            ),
        )
    conn.commit()
    return order_id


def update_status(
    conn: sqlite3.Connection, order_id: int, status: str, **fields
) -> None:
    assignments = ["status = ?"]
    params: list = [status]
    for key, value in fields.items():
        assignments.append(f"{key} = ?")
        params.append(value)
    params.append(order_id)
    conn.execute(f"UPDATE orders SET {', '.join(assignments)} WHERE id = ?", params)


def get_order(conn: sqlite3.Connection, order_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if row is None:
        return None
    items = conn.execute(
        "SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (order_id,)
    ).fetchall()
    return {
        "id": row["id"],
        "business_id": row["business_id"],
        "customer_id": row["customer_id"],
        "status": row["status"],
        "total_minor": row["total_minor"],
        "raw_message": row["raw_message"],
        "language": row["language"],
        "input_type": row["input_type"],
        "created_at": row["created_at"],
        "approved_by": row["approved_by"],
        "idempotency_key": row["idempotency_key"],
        "hold_reason": row["hold_reason"],
        "items": [dict(item) for item in items],
    }


def list_orders(conn: sqlite3.Connection, business_id: int, limit: int = 50) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM orders WHERE business_id = ? ORDER BY id DESC LIMIT ?",
        (business_id, limit),
    ).fetchall()
    orders = []
    for row in rows:
        items = conn.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (row["id"],)
        ).fetchall()
        orders.append(
            {
                "id": row["id"],
                # The list view needs the same fields as get_order: the PWA showed
                # every listed order as "Walk-in" because customer_id was missing.
                "business_id": row["business_id"],
                "customer_id": row["customer_id"],
                "status": row["status"],
                "total_minor": row["total_minor"],
                "raw_message": row["raw_message"],
                "language": row["language"],
                "input_type": row["input_type"],
                "created_at": row["created_at"],
                "approved_by": row["approved_by"],
                "hold_reason": row["hold_reason"],
                "items": [dict(item) for item in items],
            }
        )
    return orders


def kpis(conn: sqlite3.Connection, business_id: int) -> dict:
    today = datetime.now(timezone.utc).date().isoformat()
    row = conn.execute(
        """
        SELECT
          COUNT(*) AS total,
          SUM(CASE WHEN status IN ('AWAITING_APPROVAL') THEN 1 ELSE 0 END) AS pending,
          SUM(CASE WHEN status = 'ON_HOLD' THEN 1 ELSE 0 END) AS on_hold,
          SUM(CASE WHEN status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed,
          SUM(CASE WHEN status IN ('AWAITING_APPROVAL','ON_HOLD') THEN IFNULL(total_minor, 0) ELSE 0 END) AS open_value
        FROM orders WHERE business_id = ?
        """,
        (business_id,),
    ).fetchone()
    today_row = conn.execute(
        "SELECT COUNT(*) AS c FROM orders WHERE business_id = ? AND substr(created_at, 1, 10) = ?",
        (business_id, today),
    ).fetchone()
    return {
        "orders_total": row["total"] or 0,
        "orders_today": today_row["c"] or 0,
        "pending": row["pending"] or 0,
        "on_hold": row["on_hold"] or 0,
        "completed": row["completed"] or 0,
        "open_value_minor": row["open_value"] or 0,
    }


# -------------------------------------------------------------------------- audit


def record_audit(
    conn: sqlite3.Connection,
    *,
    business_id: int | None,
    actor: str,
    action: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict | None = None,
) -> int:
    cursor = conn.execute(
        """
        INSERT INTO audit_events
            (business_id, actor, action, entity_type, entity_id, details_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            business_id,
            actor,
            action,
            entity_type,
            entity_id,
            json.dumps(details or {}, ensure_ascii=False),
            now_iso(),
        ),
    )
    return int(cursor.lastrowid)


def list_audit(conn: sqlite3.Connection, limit: int = 30) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM audit_events ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [
        {
            "id": row["id"],
            "actor": row["actor"],
            "action": row["action"],
            "entity": f"{row['entity_type']}:{row['entity_id']}"
            if row["entity_type"]
            else None,
            "details": json.loads(row["details_json"] or "{}"),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def list_approvals(conn: sqlite3.Connection, limit: int = 30) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM approvals ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(row) for row in rows]


# ------------------------------------------------------------------------ reports


def sales_by_product(conn: sqlite3.Connection, business_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT p.sku, p.name,
               SUM(oi.approved_qty) AS units,
               SUM(oi.approved_qty * IFNULL(oi.unit_price_minor, 0)) AS revenue_minor
        FROM order_items oi
        JOIN orders o ON o.id = oi.order_id
        JOIN products p ON p.id = oi.product_id
        WHERE o.business_id = ? AND o.status = 'COMPLETED'
        GROUP BY p.id
        ORDER BY revenue_minor DESC, units DESC
        """,
        (business_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def completed_totals(conn: sqlite3.Connection, business_id: int) -> dict:
    row = conn.execute(
        """
        SELECT COUNT(*) AS orders,
               IFNULL(SUM(total_minor), 0) AS revenue_minor,
               IFNULL(SUM((SELECT SUM(approved_qty) FROM order_items oi WHERE oi.order_id = o.id)), 0) AS units
        FROM orders o
        WHERE o.business_id = ? AND o.status = 'COMPLETED'
        """,
        (business_id,),
    ).fetchone()
    return {
        "orders": row["orders"] or 0,
        "revenue_minor": row["revenue_minor"] or 0,
        "units": row["units"] or 0,
    }


def credit_exposure(conn: sqlite3.Connection, business_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT key, name, credit_limit_minor, unpaid_minor FROM customers "
        "WHERE business_id = ? ORDER BY unpaid_minor DESC",
        (business_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def stock_value_minor(conn: sqlite3.Connection, business_id: int) -> int:
    row = conn.execute(
        "SELECT IFNULL(SUM(price_minor * stock_qty), 0) AS value FROM products WHERE business_id = ?",
        (business_id,),
    ).fetchone()
    return int(row["value"] or 0)


# ---------------------------------------------------------- application reads
# Raw business-scoped rows for the application/API layer. These never compute
# business rules and never leave the business boundary: the caller must pass the
# business id from a resolved ActorContext, never from a request body.


def catalogue_rows(conn: sqlite3.Connection, business_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM products WHERE business_id = ? ORDER BY sku", (business_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def get_product(conn: sqlite3.Connection, business_id: int, sku: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM products WHERE business_id = ? AND sku = ?", (business_id, sku)
    ).fetchone()
    return dict(row) if row else None


def customer_rows(conn: sqlite3.Connection, business_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM customers WHERE business_id = ? ORDER BY name", (business_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def get_customer(conn: sqlite3.Connection, business_id: int, key: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM customers WHERE business_id = ? AND key = ?", (business_id, key)
    ).fetchone()
    return dict(row) if row else None


def product_sku_map(conn: sqlite3.Connection, business_id: int) -> dict[int, str]:
    """Database row id -> SKU, so an API item can name a SKU, not an internal id."""
    rows = conn.execute(
        "SELECT id, sku FROM products WHERE business_id = ?", (business_id,)
    ).fetchall()
    return {int(row["id"]): str(row["sku"]) for row in rows}


# ------------------------------------------------------------------------- auth
# Identity queries. Callers own the transaction; these functions do not commit.


def first_business(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT * FROM businesses ORDER BY id LIMIT 1").fetchone()
    return dict(row) if row else None


def get_business(conn: sqlite3.Connection, business_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM businesses WHERE id = ?", (int(business_id),)
    ).fetchone()
    return dict(row) if row else None


def owner_user_for_business(
    conn: sqlite3.Connection, business_id: int
) -> dict | None:
    row = conn.execute(
        "SELECT * FROM users WHERE business_id = ? AND role = 'owner' ORDER BY id LIMIT 1",
        (int(business_id),),
    ).fetchone()
    return dict(row) if row else None


def create_user(
    conn: sqlite3.Connection,
    *,
    business_id: int,
    name: str,
    role: str,
    email: str,
    password_hash: str,
) -> int:
    cursor = conn.execute(
        """INSERT INTO users
             (business_id, name, role, email, password_hash, is_active, created_at)
           VALUES (?, ?, ?, ?, ?, 1, ?)""",
        (int(business_id), name, role, email, password_hash, now_iso()),
    )
    return int(cursor.lastrowid)


def set_user_credentials(
    conn: sqlite3.Connection,
    user_id: int,
    *,
    email: str,
    password_hash: str,
    name: str | None = None,
) -> None:
    if name:
        conn.execute(
            "UPDATE users SET email = ?, password_hash = ?, name = ? WHERE id = ?",
            (email, password_hash, name, int(user_id)),
        )
    else:
        conn.execute(
            "UPDATE users SET email = ?, password_hash = ? WHERE id = ?",
            (email, password_hash, int(user_id)),
        )


def user_by_email(conn: sqlite3.Connection, email: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM users WHERE lower(email) = lower(?) AND email IS NOT NULL",
        (email,),
    ).fetchone()
    return dict(row) if row else None


def user_by_id(conn: sqlite3.Connection, user_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM users WHERE id = ?", (int(user_id),)
    ).fetchone()
    return dict(row) if row else None


def touch_last_login(
    conn: sqlite3.Connection, user_id: int, when: str
) -> None:
    conn.execute(
        "UPDATE users SET last_login_at = ? WHERE id = ?", (when, int(user_id))
    )


def memberships_for_user(
    conn: sqlite3.Connection, user_id: int
) -> list[dict]:
    rows = conn.execute(
        """
        SELECT m.*, b.name AS business_name, b.type AS business_type
        FROM business_memberships m JOIN businesses b ON b.id = m.business_id
        WHERE m.user_id = ? ORDER BY m.is_default DESC, m.id
        """,
        (int(user_id),),
    ).fetchall()
    return [dict(row) for row in rows]


def membership_for(
    conn: sqlite3.Connection, user_id: int, business_id: int
) -> dict | None:
    row = conn.execute(
        """
        SELECT m.*, b.name AS business_name, b.type AS business_type
        FROM business_memberships m JOIN businesses b ON b.id = m.business_id
        WHERE m.user_id = ? AND m.business_id = ?
        """,
        (int(user_id), int(business_id)),
    ).fetchone()
    return dict(row) if row else None


def ensure_membership(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    business_id: int,
    role: str,
    branch_id: int | None = None,
    is_default: bool = False,
) -> None:
    conn.execute(
        """
        INSERT INTO business_memberships
            (user_id, business_id, role, branch_id, is_default, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (user_id, business_id) DO UPDATE SET
            role = excluded.role,
            branch_id = excluded.branch_id
        """,
        (
            int(user_id),
            int(business_id),
            role,
            branch_id,
            1 if is_default else 0,
            now_iso(),
        ),
    )


def insert_session(
    conn: sqlite3.Connection,
    *,
    token_hash: str,
    user_id: int,
    business_id: int,
    branch_id: int | None,
    csrf_token: str,
    created_at: str,
    expires_at: str,
) -> int:
    cursor = conn.execute(
        """INSERT INTO sessions
             (token_hash, user_id, business_id, branch_id, csrf_token,
              created_at, expires_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            token_hash,
            int(user_id),
            int(business_id),
            branch_id,
            csrf_token,
            created_at,
            expires_at,
        ),
    )
    return int(cursor.lastrowid)


def session_by_token_hash(
    conn: sqlite3.Connection, token_hash: str
) -> dict | None:
    row = conn.execute(
        "SELECT * FROM sessions WHERE token_hash = ?", (token_hash,)
    ).fetchone()
    return dict(row) if row else None


def revoke_session(
    conn: sqlite3.Connection, token_hash: str, when: str
) -> int:
    cursor = conn.execute(
        "UPDATE sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
        (when, token_hash),
    )
    return int(cursor.rowcount or 0)


def revoke_user_sessions(
    conn: sqlite3.Connection, user_id: int, when: str
) -> int:
    cursor = conn.execute(
        "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
        (when, int(user_id)),
    )
    return int(cursor.rowcount or 0)


# --------------------------------------------------------------- idempotency
# A row starts at status_code = 0 (in progress) and is completed with the JSON
# response. Callers own the transaction.


def idempotency_get(
    conn: sqlite3.Connection, business_id: int, key: str
) -> dict | None:
    row = conn.execute(
        "SELECT * FROM idempotency_records WHERE business_id = ? AND idempotency_key = ?",
        (int(business_id), key),
    ).fetchone()
    return dict(row) if row else None


def idempotency_begin(
    conn: sqlite3.Connection,
    *,
    business_id: int,
    user_id: int | None,
    key: str,
    request_hash: str,
    method: str,
    path: str,
    created_at: str,
) -> None:
    conn.execute(
        """INSERT INTO idempotency_records
             (business_id, user_id, idempotency_key, request_hash, method, path,
              status_code, response_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?, 0, '', ?)""",
        (
            int(business_id),
            user_id,
            key,
            request_hash,
            method,
            path,
            created_at,
        ),
    )


def idempotency_finish(
    conn: sqlite3.Connection,
    business_id: int,
    key: str,
    status_code: int,
    response_json: str,
) -> None:
    conn.execute(
        "UPDATE idempotency_records SET status_code = ?, response_json = ? "
        "WHERE business_id = ? AND idempotency_key = ?",
        (int(status_code), response_json, int(business_id), key),
    )


def idempotency_delete(
    conn: sqlite3.Connection, business_id: int, key: str
) -> None:
    conn.execute(
        "DELETE FROM idempotency_records WHERE business_id = ? AND idempotency_key = ?",
        (int(business_id), key),
    )
