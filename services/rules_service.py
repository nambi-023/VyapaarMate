"""Deterministic business rules: customer pricing and credit.

The language model never decides whether a purchase is financially allowed; these
functions do, with plain arithmetic over stored integers (paise).
"""

from __future__ import annotations

from dataclasses import dataclass

import config

DISTRIBUTOR_MIN_ORDER_PAISE = 100_000  # ₹1,000


@dataclass
class RuleOutcome:
    code: str
    severity: str  # info | hold
    message: str


def apply_rules(lines: list[dict], customer: dict | None, business: dict | None) -> tuple[list[RuleOutcome], int]:
    """Apply customer price overrides, then credit rules. Returns (outcomes, total_paise)."""
    outcomes: list[RuleOutcome] = []
    business_type = (business or {}).get("type", config.DEMO_BUSINESS_TYPE)
    prices = (customer or {}).get("prices_paise") or {}

    total = 0
    for line in lines:
        price = line.get("unit_price_paise") or 0
        sku = line.get("product_id")
        if sku and sku in prices:
            price = int(prices[sku])
            line["unit_price_paise"] = price
            outcomes.append(
                RuleOutcome(
                    "CUSTOMER_PRICE",
                    "info",
                    f"Customer price applied to {line.get('product')}: ₹{price / 100:.2f}",
                )
            )
        line["line_total_paise"] = price * int(line.get("quantity") or 0)
        total += line["line_total_paise"]

    if not customer:
        outcomes.append(
            RuleOutcome("NO_CUSTOMER", "info", "Walk-in order: no customer credit rules applied.")
        )
        return outcomes, total

    limit = int(customer.get("credit_limit_paise") or 0)
    unpaid = int(customer.get("unpaid_paise") or 0)

    if unpaid > 0:
        severity = "hold" if business_type == config.DISTRIBUTOR_TYPE else "info"
        outcomes.append(
            RuleOutcome(
                "UNPAID_BALANCE",
                severity,
                f"{customer['name']} has ₹{unpaid / 100:.2f} unpaid.",
            )
        )

    if limit <= 0:
        outcomes.append(
            RuleOutcome("CASH_ONLY", "info", "Cash-only customer: no credit extended.")
        )
    else:
        available = limit - unpaid
        if total > available:
            outcomes.append(
                RuleOutcome(
                    "CREDIT_LIMIT_EXCEEDED",
                    "hold",
                    f"Order ₹{total / 100:.2f} exceeds the available credit "
                    f"₹{available / 100:.2f} (limit ₹{limit / 100:.2f}, unpaid ₹{unpaid / 100:.2f}).",
                )
            )
        else:
            outcomes.append(
                RuleOutcome(
                    "CREDIT_OK",
                    "info",
                    f"Within credit: ₹{available / 100:.2f} available after this order.",
                )
            )

    if business_type == config.DISTRIBUTOR_TYPE and total < DISTRIBUTOR_MIN_ORDER_PAISE:
        outcomes.append(
            RuleOutcome(
                "BULK_MINIMUM",
                "info",
                f"Distributor minimum is ₹{DISTRIBUTOR_MIN_ORDER_PAISE / 100:.0f}; "
                f"this order is ₹{total / 100:.2f}.",
            )
        )

    return outcomes, total
