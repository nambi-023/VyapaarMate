"""Orders survive a process restart because they live in SQLite, not the session."""

from __future__ import annotations

import pytest

from database import repositories
from database.connection import connect, init_db
from helpers import install_stub, prepared


@pytest.fixture
def stub(monkeypatch):
    return install_stub(monkeypatch)


def test_order_survives_a_new_connection(tmp_path, stub):
    from data.seed import ensure_seeded

    path = tmp_path / "restart.db"
    conn = connect(path)
    init_db(conn)
    business = ensure_seeded(conn)

    order = prepared(conn, business, "2 packet parle-g")
    conn.close()

    reopened = connect(path)
    stored = repositories.get_order(reopened, order["db_order_id"])

    assert stored is not None
    assert stored["raw_message"] == "2 packet parle-g"
    assert stored["status"] == "AWAITING_APPROVAL"
    assert stored["total_minor"] == 5000
    assert len(stored["items"]) == 1
    reopened.close()


def test_seeding_twice_does_not_duplicate(db):
    from data.seed import ensure_seeded

    conn, business = db
    before = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
    ensure_seeded(conn)
    after = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]

    assert before == after == 10
    customers = conn.execute("SELECT COUNT(*) AS c FROM customers").fetchone()["c"]
    assert customers == 3


def test_kpis_reflect_stored_orders(db, stub):
    conn, business = db
    prepared(conn, business, "2 packet parle-g")
    prepared(conn, business, "9 packet surf excel")  # on hold

    stats = repositories.kpis(conn, business["id"])

    assert stats["orders_total"] == 2
    assert stats["pending"] == 1
    assert stats["on_hold"] == 1
    assert stats["orders_today"] == 2


def test_history_is_newest_first(db, stub):
    conn, business = db
    first = prepared(conn, business, "1 packet parle-g")
    second = prepared(conn, business, "1 kg sugar")

    orders = repositories.list_orders(conn, business["id"])
    assert [order["id"] for order in orders][:2] == [second["db_order_id"], first["db_order_id"]]
