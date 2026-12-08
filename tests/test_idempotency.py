"""A double click must not write twice."""

from __future__ import annotations

import pytest

from core.approval import commit
from helpers import install_stub, prepared


@pytest.fixture
def stub(monkeypatch):
    return install_stub(monkeypatch)


def test_same_key_twice_writes_once(db, stub):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g")

    first = commit(conn, order["db_order_id"], idempotency_key="click-1")
    stock_after_first = conn.execute(
        "SELECT stock_qty FROM products WHERE sku = 'P007'"
    ).fetchone()["stock_qty"]

    second = commit(conn, order["db_order_id"], idempotency_key="click-1")
    stock_after_second = conn.execute(
        "SELECT stock_qty FROM products WHERE sku = 'P007'"
    ).fetchone()["stock_qty"]

    assert first.ok and second.ok
    assert second.idempotent_replay is True
    assert stock_after_first == stock_after_second

    approvals = conn.execute("SELECT COUNT(*) AS c FROM approvals").fetchone()["c"]
    assert approvals == 1
