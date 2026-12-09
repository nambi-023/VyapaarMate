"""PostgreSQL-specific tests (M7).

These run only when `VM_TEST_DATABASE_URL` points at a real server:

    VM_TEST_DATABASE_URL=postgresql://postgres:@127.0.0.1:5432/postgres \
        python -m pytest tests/test_postgres.py -q

The rest of the suite runs on the same server too: set the same variable and run
`pytest`. Each test gets its own schema, dropped afterwards, so nothing is shared.

What this file adds beyond the shared suite: generated IDs, migrations on
PostgreSQL, and two real concurrent connections competing for one order and for
the last unit of stock.
"""

from __future__ import annotations

import os
import threading

import pytest

from database.dialect import connect_postgres
from database.migrate import current_version, migrate

pytestmark = pytest.mark.skipif(
    not os.environ.get("VM_TEST_DATABASE_URL"),
    reason="set VM_TEST_DATABASE_URL to run PostgreSQL tests",
)


@pytest.fixture
def pg_url() -> str:
    return os.environ["VM_TEST_DATABASE_URL"]


def _second_connection(conn, pg_url: str):
    other = connect_postgres(pg_url)
    schema = conn.execute("SELECT current_schema() AS name").fetchone()["name"]
    other.execute(f"SET search_path TO {schema}")
    other.commit()
    return other


def test_migrations_apply_and_are_idempotent(db):
    conn, _business = db
    assert current_version(conn) == "0005"
    assert migrate(conn) == []
    rows = conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
    assert [row["version"] for row in rows] == [
        "0001",
        "0002",
        "0003",
        "0004",
        "0005",
    ]


def test_generated_ids_come_back_for_inserts(db):
    conn, business = db
    first = conn.execute(
        "INSERT INTO customers (business_id, key, name, credit_limit_minor, unpaid_minor, prices_json) "
        "VALUES (?, ?, ?, 0, 0, '{}')",
        (business["id"], "gen-1", "Gen One"),
    )
    assert first.lastrowid and first.lastrowid > 0
    second = conn.execute(
        "INSERT INTO customers (business_id, key, name, credit_limit_minor, unpaid_minor, prices_json) "
        "VALUES (?, ?, ?, 0, 0, '{}')",
        (business["id"], "gen-2", "Gen Two"),
    )
    assert second.lastrowid > first.lastrowid
    conn.commit()


def test_duplicate_insert_raises_the_same_integrity_error(db):
    conn, business = db
    conn.execute(
        "INSERT INTO customers (business_id, key, name, credit_limit_minor, unpaid_minor, prices_json) "
        "VALUES (?, ?, ?, 0, 0, '{}')",
        (business["id"], "dup-key", "First"),
    )
    conn.commit()
    with pytest.raises(conn.integrity_errors):
        conn.execute(
            "INSERT INTO customers (business_id, key, name, credit_limit_minor, unpaid_minor, prices_json) "
            "VALUES (?, ?, ?, 0, 0, '{}')",
            (business["id"], "dup-key", "Second"),
        )
    conn.rollback()


def test_two_connections_cannot_both_approve_one_order(db, pg_url):
    from application.context import system_context
    from application import orders as order_use_cases
    from core.approval import ApprovalError, commit

    conn, business = db
    ctx = system_context(business)
    prepared = order_use_cases.prepare_order_for(
        conn, ctx, "2 packet Parle-G", customer_key=None
    )
    order_id = int(prepared["db_order_id"])
    assert prepared["db_status"] == "AWAITING_APPROVAL"

    other = _second_connection(conn, pg_url)
    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()

    def approve(connection, actor):
        try:
            barrier.wait(timeout=10)
            commit(connection, order_id, actor=actor, idempotency_key=f"race-{actor}")
            with lock:
                outcomes.append("committed")
        except ApprovalError:
            with lock:
                outcomes.append("rejected")
        finally:
            connection.rollback()

    threads = [
        threading.Thread(target=approve, args=(conn, "a")),
        threading.Thread(target=approve, args=(other, "b")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    other.close()
    try:
        assert sorted(outcomes) == ["committed", "rejected"], outcomes
        assert conn.execute(
            "SELECT status FROM orders WHERE id = ?", (order_id,)
        ).fetchone()["status"] == "COMPLETED"
        count = conn.execute(
            "SELECT COUNT(*) AS c FROM stock_movements WHERE order_id = ? AND reason = 'sale'",
            (order_id,),
        ).fetchone()["c"]
        stored = conn.execute(
            "SELECT COUNT(*) AS c FROM order_items WHERE order_id = ?", (order_id,)
        ).fetchone()["c"]
        assert count == stored
    finally:
        # Do not leave a half-open transaction on the shared fixture connection.
        conn.rollback()


def test_two_connections_cannot_oversell_the_last_units(db, pg_url):
    from database import repositories

    conn, business = db
    product = conn.execute(
        "SELECT id, stock_qty FROM products WHERE business_id = ? AND sku = 'P007'",
        (business["id"],),
    ).fetchone()
    conn.execute("UPDATE products SET stock_qty = 1 WHERE id = ?", (product["id"],))
    conn.commit()

    other = _second_connection(conn, pg_url)
    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()

    def sell(connection):
        try:
            barrier.wait(timeout=10)
            repositories.apply_stock_delta(
                connection, business["id"], int(product["id"]), -1, reason="sale"
            )
            connection.commit()
            with lock:
                outcomes.append("sold")
        except ValueError:
            connection.rollback()
            with lock:
                outcomes.append("refused")
        finally:
            connection.rollback()

    threads = [
        threading.Thread(target=sell, args=(conn,)),
        threading.Thread(target=sell, args=(other,)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    other.close()
    try:
        assert sorted(outcomes) == ["refused", "sold"], outcomes
        left = conn.execute(
            "SELECT stock_qty FROM products WHERE id = ?", (product["id"],)
        ).fetchone()["stock_qty"]
        assert left == 0
        ledger = conn.execute(
            "SELECT COUNT(*) AS c FROM stock_movements WHERE product_id = ? AND reason = 'sale'",
            (product["id"],),
        ).fetchone()["c"]
        # One refusal wrote no ledger row.
        assert ledger == 1
    finally:
        conn.rollback()
