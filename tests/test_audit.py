"""Every prepared and approved order leaves an audit trail."""

from __future__ import annotations

import pytest

from core.approval import commit, reject
from database import repositories
from helpers import install_stub, prepared


@pytest.fixture
def stub(monkeypatch):
    return install_stub(monkeypatch)


def test_preparing_writes_an_audit_row(db, stub):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g")

    events = repositories.list_audit(conn)
    assert any(event["action"] == "order.prepared" for event in events)
    prepared_event = next(event for event in events if event["action"] == "order.prepared")
    assert prepared_event["entity"] == f"order:{order['db_order_id']}"


def test_approval_writes_audit_and_approval_rows(db, stub):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g")
    commit(conn, order["db_order_id"], idempotency_key="audit-1")

    events = repositories.list_audit(conn)
    approval_event = next(event for event in events if event["action"] == "order.approved")
    assert approval_event["actor"] == "owner"
    assert approval_event["details"]["idempotency_key"] == "audit-1"
    assert approval_event["details"]["stock_after"]

    approvals = repositories.list_approvals(conn)
    assert len(approvals) == 1
    assert approvals[0]["decision"] == "approved"


def test_rejection_is_audited(db, stub):
    conn, business = db
    order = prepared(conn, business, "2 packet parle-g")
    reject(conn, order["db_order_id"], note="customer cancelled")

    actions = [event["action"] for event in repositories.list_audit(conn)]
    assert "order.rejected" in actions
    assert repositories.list_approvals(conn)[0]["decision"] == "rejected"
