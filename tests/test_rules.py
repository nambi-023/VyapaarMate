"""Deterministic business rules: customer price, credit limit, unpaid balance."""

from __future__ import annotations

from services.rules_service import apply_rules


def line(sku: str, name: str, quantity: int, price_paise: int) -> dict:
    return {
        "product_id": sku,
        "product": name,
        "quantity": quantity,
        "unit_price_paise": price_paise,
    }


RETAILER = {"type": "retailer"}
DISTRIBUTOR = {"type": "distributor"}


def test_customer_price_override_changes_the_total():
    customer = {
        "name": "Kumar Provision (demo)",
        "credit_limit_paise": 0,
        "unpaid_paise": 0,
        "prices_paise": {"P002": 52_000},
    }
    lines = [line("P002", "India Gate Basmati Rice 5kg", 1, 55_000)]

    outcomes, total = apply_rules(lines, customer, RETAILER)

    assert total == 52_000
    assert any(outcome.code == "CUSTOMER_PRICE" for outcome in outcomes)


def test_credit_limit_hold_carries_the_numbers():
    customer = {
        "name": "Kumar Provision (demo)",
        "credit_limit_paise": 300_000,  # ₹3,000
        "unpaid_paise": 280_000,        # ₹2,800
        "prices_paise": {},
    }
    lines = [line("P007", "Parle-G Biscuits 250g", 4, 2_500)]  # ₹100 → fits

    outcomes, total = apply_rules(lines, customer, RETAILER)
    assert total == 10_000
    assert not any(outcome.severity == "hold" for outcome in outcomes)

    lines = [line("P001", "Aashirvaad Wheat Flour 5kg", 3, 26_000)]  # ₹780 → does not fit
    outcomes, total = apply_rules(lines, customer, RETAILER)
    assert any(outcome.code == "CREDIT_LIMIT_EXCEEDED" for outcome in outcomes)
    hold = next(outcome for outcome in outcomes if outcome.severity == "hold")
    assert "₹200.00" in hold.message  # available credit
    assert total == 78_000


def test_cash_only_customer_is_not_a_hold():
    customer = {
        "name": "Anand General Store (demo)",
        "credit_limit_paise": 0,
        "unpaid_paise": 0,
        "prices_paise": {},
    }
    outcomes, total = apply_rules([line("P007", "Parle-G", 2, 2_500)], customer, RETAILER)

    assert total == 5_000
    assert any(outcome.code == "CASH_ONLY" for outcome in outcomes)
    assert not any(outcome.severity == "hold" for outcome in outcomes)


def test_distributor_unpaid_balance_is_a_hold():
    customer = {
        "name": "Wholesale Buyer (demo)",
        "credit_limit_paise": 1_000_000,
        "unpaid_paise": 50_000,
        "prices_paise": {},
    }
    outcomes, _ = apply_rules([line("P007", "Parle-G", 2, 2_500)], customer, DISTRIBUTOR)

    unpaid = next(outcome for outcome in outcomes if outcome.code == "UNPAID_BALANCE")
    assert unpaid.severity == "hold"


def test_walk_in_order_skips_customer_rules():
    outcomes, total = apply_rules([line("P007", "Parle-G", 1, 2_500)], None, RETAILER)

    assert total == 2_500
    assert [outcome.code for outcome in outcomes] == ["NO_CUSTOMER"]
