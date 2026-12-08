"""Shared test helpers: a deterministic matcher stub (no embedder involved)."""

from __future__ import annotations

import order_engine
from services.matching import Candidate

KEYWORDS = {
    "parle": "P007",
    "sugar": "P006",
    "surf": "P010",
    "aashirvaad": "P001",
    "salt": "P003",
    "oil": "P004",
    "dal": "P005",
    "rice": "P002",
    "coffee": "P008",
    "colgate": "P009",
}


def install_stub(monkeypatch, score: float = 0.93):
    """Replace order_engine.candidates with a keyword lookup over the catalogue."""

    def fake_candidates(text, products, **kwargs):  # noqa: ANN001, ARG001
        phrase = text.lower()
        sku = next((value for key, value in KEYWORDS.items() if key in phrase), None)
        ranked = [
            Candidate(product["id"], product["name"], product["price"], product["stock"], score)
            for product in products
            if product["id"] == sku
        ]
        if not ranked:
            ranked = [Candidate("P003", "Tata Salt 1kg", 28, 50, 0.21)]
        return ranked

    monkeypatch.setattr(order_engine, "candidates", fake_candidates)
    return fake_candidates


def prepared(conn, business, text: str = "2 packet parle-g", customer=None) -> dict:
    return order_engine.prepare_order(
        text, business=business, conn=conn, customer=customer
    )
