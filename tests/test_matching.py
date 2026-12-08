"""The four decision rules, tested on hand-built candidates (no embedder)."""

from __future__ import annotations

from services.matching import Candidate, decide, line_quantity, pack_of


def candidate(product_id: str, name: str, score: float, price: int = 100, stock: int = 10) -> Candidate:
    return Candidate(product_id, name, price, stock, score, {"alias_hits": [], "exact_name": False})


def test_clear_match():
    decision = decide([candidate("P003", "Tata Salt 1kg", 0.91), candidate("P006", "Sugar 1kg", 0.30)])

    assert decision.label == "match"
    assert decision.product_id == "P003"
    assert decision.reasons


def test_low_score_abstains():
    decision = decide([candidate("P003", "Tata Salt 1kg", 0.41)])

    assert decision.label == "abstain"
    assert decision.product_id is None
    assert "0.410" in decision.reasons[0]


def test_pack_conflict_forces_confirmation():
    decision = decide(
        [candidate("P001", "Aashirvaad Wheat Flour 5kg", 0.93)],
        pack_hint=(10.0, "kg"),
    )

    assert decision.pack_conflict is True
    assert decision.label == "needs_confirmation"
    assert any("10kg" in reason and "5kg" in reason for reason in decision.reasons)


def test_matching_pack_does_not_conflict():
    decision = decide(
        [candidate("P001", "Aashirvaad Wheat Flour 5kg", 0.93)],
        pack_hint=(5.0, "kg"),
    )

    assert decision.pack_conflict is False
    assert decision.label == "match"


def test_close_call_between_two_products_asks():
    decision = decide(
        [
            candidate("P004", "Sunflower Cooking Oil 1L", 0.74),
            candidate("P005", "Toor Dal 1kg", 0.72),
        ]
    )

    assert decision.label == "needs_confirmation"
    assert len(decision.alternatives) == 1


def test_pack_of_parses_catalogue_names():
    assert pack_of("Aashirvaad Wheat Flour 5kg") == (5.0, "kg")
    assert pack_of("Parle-G Biscuits 250g") == (250.0, "g")
    assert pack_of("Bru Instant Coffee 100g") == (100.0, "g")
    assert pack_of("No pack here") is None


def test_line_quantity_converts_weight_to_packs():
    # 10 kg of a 5 kg pack is two packs.
    assert line_quantity(10, (10.0, "kg"), "Aashirvaad Wheat Flour 5kg") == (2, None)
    # 2 kg of a 5 kg pack cannot be sold as a fraction, and is flagged.
    quantity, note = line_quantity(2, (2.0, "kg"), "Aashirvaad Wheat Flour 5kg")
    assert quantity == 2
    assert note and "does not divide" in note
