"""Payments reduce the stored outstanding balance; nothing is faked."""

from __future__ import annotations

import pytest

from database import repositories


def unpaid_of(conn, key: str) -> int:
    row = conn.execute("SELECT unpaid_minor FROM customers WHERE key = ?", (key,)).fetchone()
    return int(row["unpaid_minor"])


def test_payment_reduces_outstanding_and_is_recorded(db):
    conn, business = db
    before = unpaid_of(conn, "C002")
    assert before == 280_000

    result = repositories.record_payment(
        conn, business["id"], "C002", 80_000, method="upi", reference="UPI-123"
    )

    assert result["balance_after_minor"] == 200_000
    assert unpaid_of(conn, "C002") == 200_000
    payment = repositories.list_payments(conn, business["id"], limit=1)[0]
    assert payment["amount_minor"] == 80_000
    assert payment["balance_after_minor"] == 200_000
    assert payment["method"] == "upi"

    audit = conn.execute(
        "SELECT action FROM audit_events ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert audit["action"] == "payment.recorded"


def test_overpayment_is_refused_and_changes_nothing(db):
    conn, business = db
    before = unpaid_of(conn, "C002")

    with pytest.raises(ValueError):
        repositories.record_payment(conn, business["id"], "C002", before + 1)

    assert unpaid_of(conn, "C002") == before
    assert repositories.list_payments(conn, business["id"]) == []


def test_payment_clears_a_credit_hold(db):
    """The credit rule reads the same unpaid column the payment writes."""
    import config
    from services.rules_service import apply_rules

    conn, business = db
    repositories.record_payment(conn, business["id"], "C002", 280_000)
    customer = conn.execute("SELECT * FROM customers WHERE key = 'C002'").fetchone()

    outcomes, total = apply_rules(
        [{"product_id": "P002", "product": "Rice", "unit_price_paise": 55_000, "quantity": 1}],
        {
            "name": customer["name"],
            "credit_limit_paise": customer["credit_limit_minor"],
            "unpaid_paise": customer["unpaid_minor"],
            "prices_paise": {},
        },
        {"type": config.DEMO_BUSINESS_TYPE},
    )

    assert total == 55_000
    assert not [outcome for outcome in outcomes if outcome.severity == "hold"]


def test_updating_a_customer_keeps_the_outstanding_balance(db):
    conn, business = db
    before = unpaid_of(conn, "C002")

    repositories.save_customer(
        conn,
        business["id"],
        key="C002",
        name="Kumar Provision (demo)",
        language="ta",
        credit_limit_minor=400_000,
    )

    row = conn.execute("SELECT * FROM customers WHERE key = 'C002'").fetchone()
    assert int(row["credit_limit_minor"]) == 400_000
    assert int(row["unpaid_minor"]) == before


def test_new_customer_is_cash_only_until_a_limit_is_set(db):
    conn, business = db
    repositories.save_customer(
        conn, business["id"], key="C004", name="Meena Stores", language="ta"
    )

    row = conn.execute("SELECT * FROM customers WHERE key = 'C004'").fetchone()
    assert row["name"] == "Meena Stores"
    assert int(row["credit_limit_minor"]) == 0
    assert int(row["unpaid_minor"]) == 0
