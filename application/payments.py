"""Customer payment use-case.

The repository owns the ledger and the balance update; this layer owns the
permission check, the allowed methods and the conversion of domain errors into
a typed failure a caller can act on.
"""

from __future__ import annotations

import sqlite3

from application import customers as customer_use_cases
from application.context import ActorContext
from application.errors import InvalidInput
from database import repositories

METHODS = ("cash", "upi", "bank", "cheque")


def record_customer_payment(
    conn: sqlite3.Connection,
    ctx: ActorContext,
    customer_key: str,
    amount_paise: int,
    *,
    method: str = "cash",
    reference: str | None = None,
) -> dict:
    ctx.require("payments.write")

    amount = int(amount_paise)
    if amount <= 0:
        raise InvalidInput(
            "Enter a payment greater than zero.",
            details={"field": "amount_paise"},
        )
    if method not in METHODS:
        raise InvalidInput(
            f"Use one of: {', '.join(METHODS)}.",
            details={"field": "method", "allowed": list(METHODS)},
        )

    # 404 for a customer outside this business, before any money is written.
    customer_use_cases.get_customer(conn, ctx, customer_key)

    try:
        result = repositories.record_payment(
            conn,
            ctx.business_id,
            customer_key,
            amount,
            method=method,
            reference=reference,
            actor=ctx.actor,
        )
    except ValueError as exc:
        raise InvalidInput(str(exc), details={"field": "amount_paise"}) from exc

    return {
        "payment_id": result["payment_id"],
        "customer": result["customer"],
        "amount_paise": result["amount_minor"],
        "balance_after_paise": result["balance_after_minor"],
    }
