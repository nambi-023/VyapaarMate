"""Approval commits stock and status in one verified transaction."""

from __future__ import annotations

import pytest

from core.approval import ApprovalError, commit, reject
from helpers import install_stub, prepared


@pytest.fixture
def stub(monkeypatch):
    return install_stub(monkeypatch)


def stock_of(conn, sku: str) -> int:
    row = conn.execute("SELECT stock_qty FROM products WHERE sku = ?", (sku,)).fetchone()
    return int(row["stock_qty"])


def test_approval_decrements_stock_and_verifies(db, stub):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g")

    before = stock_of(conn, "P007")
    verification = commit(conn, order["db_order_id"], actor="owner", idempotency_key="k-1")

    assert verification.ok is True
    assert verification.verified is True
    assert verification.status == "COMPLETED"
    assert stock_of(conn, "P007") == before - 2
    assert verification.stock_after

    row = conn.execute(
        "SELECT status, approved_by FROM orders WHERE id = ?", (order["db_order_id"],)
    ).fetchone()
    assert row["status"] == "COMPLETED"
    assert row["approved_by"] == "owner"


def test_rejection_writes_no_stock_change(db, stub):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g")
    before = stock_of(conn, "P007")

    verification = reject(conn, order["db_order_id"], note="customer cancelled")

    assert verification.ok is True
    assert stock_of(conn, "P007") == before
    row = conn.execute(
        "SELECT status FROM orders WHERE id = ?", (order["db_order_id"],)
    ).fetchone()
    assert row["status"] == "REJECTED"


def test_insufficient_stock_blocks_commit(db, stub, monkeypatch):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g")

    # Someone else bought the stock between preparation and approval.
    conn.execute("UPDATE products SET stock_qty = 1 WHERE sku = 'P007'")
    conn.commit()

    with pytest.raises(ApprovalError):
        commit(conn, order["db_order_id"], idempotency_key="k-2")

    row = conn.execute(
        "SELECT status FROM orders WHERE id = ?", (order["db_order_id"],)
    ).fetchone()
    assert row["status"] == "AWAITING_APPROVAL"
    assert stock_of(conn, "P007") == 1


def test_cannot_commit_a_held_order(db, stub):
    conn, business = db
    order = prepared(conn, business, "9 packet surf excel")  # stock is 8

    with pytest.raises(ApprovalError):
        commit(conn, order["db_order_id"])


def test_cannot_commit_twice_with_different_keys(db, stub):
    conn, business = db
    order = prepared(conn, business, "1 packet parle-g")

    commit(conn, order["db_order_id"], idempotency_key="first")
    with pytest.raises(ApprovalError):
        commit(conn, order["db_order_id"], idempotency_key="second")


def test_multi_line_commit_updates_every_line(db, stub):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g, 1 kg sugar")

    sugar_before = stock_of(conn, "P006")
    parle_before = stock_of(conn, "P007")
    commit(conn, order["db_order_id"], idempotency_key="multi")

    assert stock_of(conn, "P007") == parle_before - 2
    assert stock_of(conn, "P006") == sugar_before - 1
