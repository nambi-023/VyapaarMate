"""Two writers, one stock pool: only one approval may take the last unit."""

from __future__ import annotations

import threading

from core.approval import ApprovalError, commit
from data.seed import ensure_seeded
from database import repositories
from database.connection import connect, init_db
from helpers import install_stub
import order_engine


def test_two_connections_cannot_oversell(tmp_path, monkeypatch):
    install_stub(monkeypatch)
    path = tmp_path / "concurrent.db"

    first_conn = connect(path)
    init_db(first_conn)
    business = ensure_seeded(first_conn)
    second_conn = connect(path)

    before = int(
        first_conn.execute(
            "SELECT stock_qty FROM products WHERE sku = 'P007'"
        ).fetchone()["stock_qty"]
    )
    repositories.adjust_stock(
        first_conn,
        business["id"],
        "P007",
        -(before - 1),
        reason="adjustment",
        note="test: leave one unit",
    )

    def draft(conn):
        return order_engine.prepare_order(
            "1 packet parle-g",
            business=business,
            conn=conn,
            items=[
                {
                    "raw": "parle-g",
                    "product_phrase": "parle-g",
                    "quantity": 1,
                }
            ],
        )

    first_order = draft(first_conn)
    second_order = draft(second_conn)
    assert first_order["total_paise"] == 2_500

    results: dict[str, object] = {}
    barrier = threading.Barrier(2)

    def approve(conn, order_id, key):
        barrier.wait()
        try:
            results[key] = commit(conn, order_id, idempotency_key=key)
        except Exception as exc:  # noqa: BLE001 - recorded for the assertion
            results[key] = exc

    threads = [
        threading.Thread(
            target=approve,
            args=(first_conn, first_order["db_order_id"], "race-a"),
        ),
        threading.Thread(
            target=approve,
            args=(second_conn, second_order["db_order_id"], "race-b"),
        ),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    verifications = [
        value for value in results.values() if hasattr(value, "verified")
    ]
    errors = [value for value in results.values() if isinstance(value, Exception)]

    assert len(verifications) == 1
    assert len(errors) == 1
    assert isinstance(errors[0], ApprovalError)
    assert verifications[0].verified is True

    stock = int(
        first_conn.execute(
            "SELECT stock_qty FROM products WHERE sku = 'P007'"
        ).fetchone()["stock_qty"]
    )
    assert stock == 0
    completed = first_conn.execute(
        "SELECT COUNT(*) AS c FROM orders WHERE status = 'COMPLETED'"
    ).fetchone()["c"]
    assert completed == 1

    first_conn.close()
    second_conn.close()
