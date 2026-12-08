"""Order engine: message -> extracted lines -> decisions -> business rules -> draft.

`prepare_order()` is the new entry point and returns a full multi-line draft.
`process_order(product_request, quantity)` is kept as a compatibility shim with
exactly the shape it had before (request, quantity, status, message, product,
total), so older callers and tests keep working.

Nothing here commits an order. Preparation is read-only apart from recording the
draft; only `core.approval.commit` may move stock or mark an order complete.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import config
from core.state_machine import to_canonical
from services import extraction as extraction_service
from services.aliases import load_aliases
from services.guard_service import inspect, inspect_quantity
from services.language import detect_language, language_label
from services.matching import candidates, decide, line_quantity
from services.response_service import customer_reply
from services.rules_service import RuleOutcome, apply_rules
from services.sie_client import default_embedder

_CATALOGUE: list[dict] | None = None


def catalogue(conn=None, business: dict | None = None) -> list[dict]:
    """The catalogue to match against.

    With a database connection this is read from SQLite, so names, prices and
    stock are the ones the shop is actually trading on. The JSON file is only the
    seed source and the fallback for callers with no database.
    """
    if conn is not None and business is not None:
        from database import repositories

        live = repositories.catalogue_for_matching(conn, business["id"])
        if live:
            return live
    global _CATALOGUE
    if _CATALOGUE is None:
        _CATALOGUE = json.loads(Path(config.CATALOGUE_PATH).read_text(encoding="utf-8"))
    return _CATALOGUE


def _merge_aliases(base: dict | None, from_db: dict | None) -> dict:
    """Hand-authored aliases plus the ones taught in the UI, without duplicates."""
    merged = {
        sku: [dict(entry) for entry in entries]
        for sku, entries in (base or {}).items()
    }
    for sku, entries in (from_db or {}).items():
        seen = {str(entry.get("alias", "")).lower() for entry in merged.get(sku, [])}
        for entry in entries:
            alias = str(entry.get("alias", "")).strip().lower()
            if alias and alias not in seen:
                merged.setdefault(sku, []).append(
                    {"alias": entry.get("alias"), "language": entry.get("language")}
                )
                seen.add(alias)
    return merged


def _blank(text: str, language: str = "en") -> dict:
    return {
        "request": text,
        "language": language,
        "language_label": language_label(language),
        "input_type": "text",
        "items": [],
        "total": None,
        "total_paise": None,
        "status": "REJECTED",
        "db_status": "REJECTED",
        "message": "",
        "warnings": [],
        "rules": [],
        "guard": {"ok": True, "flags": []},
        "customer": None,
        "hold_reason": None,
        "sie": {"model": config.SIE_MODEL, "degraded": False, "latency_ms": 0.0},
        "timings": {},
        "db_order_id": None,
        "reply": "",
    }


def _line_status(label: str, quantity: int, stock: int | None) -> str:
    if label == "abstain":
        return "CLARIFICATION_REQUIRED"
    if label == "needs_confirmation":
        return "CUSTOMER_CONFIRMATION_REQUIRED"
    if stock is not None and quantity > stock:
        return "ON_HOLD"
    return "AWAITING_HUMAN_APPROVAL"


def prepare_order(
    text: str,
    *,
    assumed_quantity: int = 1,
    items: list[dict] | None = None,
    customer: dict | None = None,
    business: dict | None = None,
    conn=None,
    input_type: str = "text",
    actor: str = "owner",
    language: str | None = None,
    embedder=None,
    aliases: dict | None = None,
) -> dict:
    started = time.perf_counter()
    embedder = embedder or default_embedder()
    aliases = aliases if aliases is not None else load_aliases()
    if conn is not None and business is not None:
        from database import repositories

        aliases = _merge_aliases(aliases, repositories.aliases_from_db(conn, business["id"]))
    language = language or detect_language(text)

    prepared = _blank(text, language)
    prepared["input_type"] = input_type

    guard = inspect(text)
    prepared["guard"] = {"ok": guard.ok, "flags": guard.flags, "messages": guard.messages}
    if not guard.ok:
        prepared["status"] = "REJECTED"
        prepared["db_status"] = "REJECTED"
        prepared["message"] = "Blocked by the guard layer: " + guard.summary
        prepared["warnings"] = list(guard.messages)
        prepared["timings"] = {"total_ms": round((time.perf_counter() - started) * 1000, 1)}
        return prepared

    extract_started = time.perf_counter()
    if items is None:
        extraction = extraction_service.parse_order(text)
        lines = extraction.lines
    else:
        lines = [
            extraction_service.Line(
                raw=item.get("raw") or text,
                product_phrase=item.get("product_phrase") or item.get("raw") or text,
                quantity=int(item["quantity"]) if item.get("quantity") is not None else 1,
                qty_assumed=bool(item.get("qty_assumed", False)),
                unit=item.get("unit"),
                pack_value=item.get("pack_value"),
                pack_unit=item.get("pack_unit"),
            )
            for item in items
        ]
    extract_ms = (time.perf_counter() - extract_started) * 1000

    if not lines:
        prepared["status"] = "CLARIFICATION_REQUIRED"
        prepared["db_status"] = "NEEDS_CLARIFICATION"
        prepared["message"] = "No product could be read from that message."
        prepared["timings"] = {"total_ms": round((time.perf_counter() - started) * 1000, 1)}
        return prepared

    if len(lines) > config.MAX_ITEMS:
        prepared["status"] = "REJECTED"
        prepared["db_status"] = "REJECTED"
        prepared["message"] = f"That message lists more than {config.MAX_ITEMS} products."
        prepared["timings"] = {"total_ms": round((time.perf_counter() - started) * 1000, 1)}
        return prepared

    match_started = time.perf_counter()
    products = catalogue(conn, business)
    built: list[dict] = []

    for line in lines:
        quantity_guard = inspect_quantity(line.quantity)
        if not quantity_guard.ok:
            prepared["status"] = "REJECTED"
            prepared["db_status"] = "REJECTED"
            prepared["message"] = quantity_guard.summary
            prepared["warnings"] = list(quantity_guard.messages)
            prepared["timings"] = {"total_ms": round((time.perf_counter() - started) * 1000, 1)}
            return prepared

        ranked = candidates(
            line.product_phrase,
            products,
            embedder=embedder,
            aliases=aliases,
            context=line.raw,
        )
        hint = (
            (line.pack_value, line.pack_unit)
            if line.pack_value is not None and line.pack_unit
            else None
        )
        decision = decide(ranked, pack_hint=hint)
        best = ranked[0] if ranked else None

        # The desk may supply a fallback quantity for messages that contain no number.
        quantity = assumed_quantity if line.qty_assumed else line.quantity
        adjust_note = None
        if decision.label == "match" and best is not None:
            quantity, adjust_note = line_quantity(quantity, hint, best.name)

        status = _line_status(decision.label, quantity, best.stock if best else None)
        # Money is paise everywhere in this pipeline; never rupees under a _paise name.
        # Prices may carry paise after an edit; round to the nearest paise.
        unit_price_paise = int(round(best.price * 100)) if best is not None else None
        line_total = (
            unit_price_paise * quantity
            if unit_price_paise is not None and status == "AWAITING_HUMAN_APPROVAL"
            else None
        )

        built.append(
            {
                "raw": line.raw,
                "product_phrase": line.product_phrase,
                "quantity": quantity,
                "requested_quantity": line.quantity,
                "qty_assumed": line.qty_assumed,
                "unit": line.unit,
                "pack_hint": f"{line.pack_value:g}{line.pack_unit}"
                if line.pack_value is not None and line.pack_unit
                else None,
                "product_id": best.product_id if best and decision.label != "abstain" else None,
                "product": best.name if best and decision.label != "abstain" else None,
                "unit_price_paise": int(round(best.price * 100))
                if best and decision.label != "abstain"
                else None,
                "unit_price": round(float(best.price), 2)
                if best and decision.label != "abstain"
                else None,
                "line_total_paise": line_total,
                "stock": best.stock if best else None,
                "status": status,
                "label": decision.label,
                "score": decision.score,
                "reasons": decision.reasons,
                "alternatives": decision.alternatives,
                "note": adjust_note,
            }
        )

    match_ms = (time.perf_counter() - match_started) * 1000

    prepared["items"] = built
    prepared["sie"] = {
        "model": embedder.model,
        "degraded": bool(embedder.degraded),
        "latency_ms": round(embedder.last_latency_ms, 1),
    }
    prepared["timings"] = {
        "extract_ms": round(extract_ms, 1),
        "match_ms": round(match_ms, 1),
    }

    # ------------------------------------------------------------------ aggregate
    blocked_clarify = [line for line in built if line["status"] == "CLARIFICATION_REQUIRED"]
    blocked_confirm = [line for line in built if line["status"] == "CUSTOMER_CONFIRMATION_REQUIRED"]
    blocked_stock = [line for line in built if line["status"] == "ON_HOLD"]

    outcomes: list[RuleOutcome] = []
    total_paise: int | None = None
    hold_reason: str | None = None

    if blocked_clarify:
        prepared["status"] = "CLARIFICATION_REQUIRED"
        prepared["db_status"] = "NEEDS_CLARIFICATION"
        prepared["message"] = (
            "Product could not be identified for: "
            + ", ".join(f'"{line["product_phrase"]}"' for line in blocked_clarify)
            + "."
        )
    elif blocked_confirm:
        first = blocked_confirm[0]
        prepared["status"] = "CUSTOMER_CONFIRMATION_REQUIRED"
        prepared["db_status"] = "NEEDS_CLARIFICATION"
        prepared["message"] = f'Did you mean {first["product"]}?'
    elif blocked_stock:
        first = blocked_stock[0]
        prepared["status"] = "ON_HOLD"
        prepared["db_status"] = "ON_HOLD"
        hold_reason = (
            f'Only {first["stock"]} units of {first["product"]} are in stock. '
            "Please confirm an alternative quantity."
        )
        prepared["message"] = hold_reason
    else:
        outcomes, total_paise = apply_rules(built, customer, business)
        # apply_rules may replace a unit price with the customer's price; keep the
        # display field in step so the UI never shows a stale catalogue price.
        for line in built:
            if line.get("unit_price_paise") is not None:
                line["unit_price"] = int(round(line["unit_price_paise"] / 100))
        prepared["rules"] = [
            {"code": outcome.code, "severity": outcome.severity, "message": outcome.message}
            for outcome in outcomes
        ]
        holds = [outcome for outcome in outcomes if outcome.severity == "hold"]
        if holds:
            prepared["status"] = "ON_HOLD"
            prepared["db_status"] = "ON_HOLD"
            hold_reason = holds[0].message
            prepared["message"] = hold_reason
        else:
            prepared["status"] = "AWAITING_HUMAN_APPROVAL"
            prepared["db_status"] = "AWAITING_APPROVAL"
            prepared["message"] = (
                "Order prepared successfully. Human approval is required before acceptance."
            )

    if prepared["status"] == "AWAITING_HUMAN_APPROVAL" and total_paise is not None:
        prepared["total_paise"] = total_paise
        prepared["total"] = int(round(total_paise / 100))
        for line in built:
            line["line_total_paise"] = line.get("line_total_paise") or 0
    else:
        prepared["total_paise"] = None
        prepared["total"] = None

    prepared["hold_reason"] = hold_reason
    prepared["warnings"] = [
        line["note"] for line in built if line.get("note")
    ] + [outcome.message for outcome in outcomes if outcome.severity == "hold"]
    prepared["customer"] = (customer or {}).get("name")

    prepared["reply"] = customer_reply(
        language,
        prepared["status"],
        {
            "items": built,
            "total_rupees": prepared["total"] if prepared["total"] is not None else "—",
            "proposed_product": built[0]["product"] if built else None,
            "hold_reason": hold_reason,
        },
    )

    prepared["timings"]["total_ms"] = round((time.perf_counter() - started) * 1000, 1)

    # ---------------------------------------------------------------- persistence
    if conn is not None and business:
        from database import repositories

        prefixed = [
            {
                **line,
                "label": line["label"],
                "score": line["score"],
                "status": line["status"],
            }
            for line in built
        ]
        order_id = repositories.create_order(
            conn,
            business_id=business["id"],
            customer_id=(customer or {}).get("id"),
            raw_message=text,
            language=language,
            lines=prefixed,
            status=to_canonical(prepared["status"]),
            total_minor=prepared["total_paise"],
            hold_reason=hold_reason,
            input_type=input_type,
        )
        repositories.record_audit(
            conn,
            business_id=business["id"],
            actor=actor,
            action="order.prepared",
            entity_type="order",
            entity_id=str(order_id),
            details={
                "status": prepared["db_status"],
                "lines": len(built),
                "sie_degraded": prepared["sie"]["degraded"],
            },
        )
        conn.commit()
        prepared["db_order_id"] = order_id

    return prepared


def process_order(product_request: str, quantity: int) -> dict:
    """Backwards-compatible single-line entry point (same shape as before)."""
    prepared = prepare_order(
        product_request,
        items=[
            {
                "raw": product_request,
                "product_phrase": product_request,
                "quantity": int(quantity),
            }
        ],
        language=detect_language(product_request),
    )
    line = prepared["items"][0] if prepared["items"] else None
    product = line["product"] if line and line["status"] in {
        "AWAITING_HUMAN_APPROVAL",
        "ON_HOLD",
    } else None

    return {
        "request": product_request,
        "quantity": quantity,
        "status": prepared["status"],
        "message": prepared["message"],
        "product": product,
        "total": prepared["total"],
    }


if __name__ == "__main__":
    request = input("Enter product request: ")
    qty = int(input("Enter quantity: "))
    order = process_order(request, qty)
    print("\nORDER RESULT")
    print("--------------------")
    for key, value in order.items():
        print(f"{key}: {value}")
