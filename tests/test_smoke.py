"""Smoke tests over the *existing* engine, run entirely offline.

These assert today's behaviour so a future refactor (S1+) cannot change it
silently. They are deliberately not an accuracy test: the embedder is a
deterministic fake (see conftest.py).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import matcher
from order_engine import process_order

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = json.loads((ROOT / "products.json").read_text(encoding="utf-8"))
BY_ID = {product["id"]: product for product in CATALOGUE}
TATA_SALT = BY_ID["P003"]


def test_exact_catalogue_name_is_a_match():
    decision, ranked = matcher.match_product("Tata Salt 1kg")

    assert decision == "MATCH"
    assert ranked[0]["id"] == "P003"
    # Identical text under the fake embedder must score (essentially) 1.0.
    assert ranked[0]["confidence"] > 0.99


def test_unrelated_text_abstains():
    decision, ranked = matcher.match_product("qwertyuiop zxcvbnm asdfgh")

    assert decision == "CLARIFY"
    assert ranked[0]["confidence"] < 0.50


def test_quantity_above_stock_goes_on_hold():
    order = process_order("Tata Salt 1kg", 999)

    assert order["status"] == "ON_HOLD"
    assert order["total"] is None
    assert "Only" in order["message"]
    assert str(TATA_SALT["stock"]) in order["message"]


def test_zero_quantity_is_rejected():
    order = process_order("Tata Salt 1kg", 0)

    assert order["status"] == "REJECTED"
    assert order["total"] is None


def test_total_is_price_times_quantity():
    order = process_order("Tata Salt 1kg", 3)

    assert order["status"] == "AWAITING_HUMAN_APPROVAL"
    assert order["product"] == TATA_SALT["name"]
    assert order["total"] == TATA_SALT["price"] * 3


def test_matcher_runs_on_the_fake_client():
    """Guard: if this fails, the suite is talking to the real API."""

    assert os.environ["SIE_API_KEY"] == "test-key-not-real-no-network"
    assert matcher.client.encode.__name__ == "fake_encode"
    assert matcher.client.encode.calls > 0
