"""Product retrieval and the decision rules.

Retrieval is SIE cosine similarity over catalogue names. `decide()` then applies
four explicit rules, in this order:

  1. best similarity below the confirm floor  -> abstain
  2. requested pack differs from the catalogue pack -> needs confirmation
  3. top two candidates closer than the margin -> needs confirmation
  4. otherwise -> match

Every decision returns human-readable reasons, because "0.71" alone is not an
explanation a shop owner can act on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

import config
from services.aliases import alias_hits, load_aliases
from services.sie_client import Embedder, default_embedder

_PACK = re.compile(
    r"(\d+(?:\.\d+)?)\s*(kg|kgs|kilo|kilos|g|gm|gms|gram|grams|ml|l|ltr|litre|liter)\b",
    re.IGNORECASE,
)
_UNIT_ALIASES = {"kgs": "kg", "kilo": "kg", "kilos": "kg", "gm": "g", "gms": "g",
                 "gram": "g", "grams": "g", "l": "litre", "ltr": "litre",
                 "liter": "litre"}


@dataclass
class Candidate:
    product_id: str
    name: str
    price: int
    stock: int
    score: float
    evidence: dict = field(default_factory=dict)


@dataclass
class Decision:
    label: str  # match | needs_confirmation | abstain
    score: float
    product_id: str | None
    reasons: list[str] = field(default_factory=list)
    alternatives: list[dict] = field(default_factory=list)
    pack_conflict: bool = False


def pack_of(name: str) -> tuple[float, str] | None:
    match = _PACK.search(name or "")
    if not match:
        return None
    unit = match.group(2).lower()
    return float(match.group(1)), _UNIT_ALIASES.get(unit, unit)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator == 0:
        return 0.0
    return float(np.dot(a, b) / denominator)


_UNIT_WORDS = {
    "kilo", "kilos", "kg", "kgs", "gram", "grams", "gm", "gms",
    "litre", "litres", "liter", "liters", "ml",
    "packet", "packets", "pack", "packs", "pkt", "piece", "pieces",
}


def _has_order_context(normalised: str, alias_tokens: int) -> bool:
    """True when the message says more than a bare local name.

    A shop-taught alias ("namak") becomes decisive evidence only when the
    message also carries a quantity, a unit or another word; a bare word can
    still be ambiguous and must stay a clarification.
    """
    if any(ch.isdigit() for ch in normalised):
        return True
    tokens = normalised.split()
    if any(token in _UNIT_WORDS for token in tokens):
        return True
    return len(tokens) > alias_tokens


def _base_pack(pack: tuple[float, str]) -> tuple[float, str]:
    """Same pack expressed in kg / litre so 500g can be compared with 1kg."""
    value, unit = pack
    if unit == "g":
        return float(value) / 1000.0, "kg"
    if unit == "ml":
        return float(value) / 1000.0, "litre"
    return float(value), unit


def candidates(
    text: str,
    products: list[dict],
    *,
    embedder: Embedder | None = None,
    aliases: dict | None = None,
    top_k: int = 3,
    context: str | None = None,
) -> list[Candidate]:
    embedder = embedder or default_embedder()
    aliases = aliases if aliases is not None else load_aliases()

    query = embedder.encode(text).vector
    hits = alias_hits(text, aliases)
    unique_alias = len(hits) == 1
    normalised = " ".join((text or "").lower().split())
    # The phrase alone has the quantity stripped from it, so context (the raw
    # customer segment) is what tells a decisive alias from a bare word.
    normalised_context = (
        normalised if context is None else " ".join(context.lower().split())
    )

    scored: list[Candidate] = []
    for product in products:
        score = _cosine(query, embedder.encode(product["name"]).vector)
        evidence = {
            "alias_hits": hits.get(product["id"], []),
            "exact_name": normalised == " ".join(product["name"].lower().split()),
        }
        if evidence["alias_hits"]:
            # A shop-taught local name that maps to exactly one SKU outranks a
            # cosine score, once the message says more than that bare name;
            # otherwise (or when several SKUs claim it) it is only a nudge.
            decisive = unique_alias and _has_order_context(
                normalised_context,
                max(len(hit.split()) for hit in evidence["alias_hits"]),
            )
            score = (
                max(score, config.ALIAS_FLOOR)
                if decisive
                else min(1.0, score + config.ALIAS_BONUS)
            )
        elif evidence["exact_name"]:
            score = min(1.0, score + config.ALIAS_BONUS)
        scored.append(
            Candidate(
                product_id=product["id"],
                name=product["name"],
                price=int(product["price"]),
                stock=int(product["stock"]),
                score=round(score, 4),
                evidence=evidence,
            )
        )

    scored.sort(key=lambda candidate: candidate.score, reverse=True)
    return scored[: max(top_k, 1)]


def decide(
    ranked: list[Candidate],
    *,
    pack_hint: tuple[float, str] | None = None,
    match_threshold: float = config.MATCH_THRESHOLD,
    confirm_threshold: float = config.CONFIRM_THRESHOLD,
    margin: float = config.AMBIGUITY_MARGIN,
) -> Decision:
    if not ranked:
        return Decision("abstain", 0.0, None, ["The catalogue returned no candidates."])

    best = ranked[0]
    alternatives = [
        {"id": c.product_id, "name": c.name, "score": c.score} for c in ranked[1:3]
    ]
    reasons: list[str] = []

    if best.score < confirm_threshold:
        return Decision(
            "abstain",
            best.score,
            None,
            [
                f"Best similarity {best.score:.3f} is below the {confirm_threshold:.2f} "
                "floor, so the desk asks instead of guessing."
            ],
            alternatives,
        )

    label = "match" if best.score >= match_threshold else "needs_confirmation"
    if label == "needs_confirmation":
        reasons.append(
            f"Similarity {best.score:.3f} is between the confirm floor "
            f"{confirm_threshold:.2f} and the match threshold {match_threshold:.2f}."
        )

    pack_conflict = False
    product_pack = pack_of(best.name)
    if pack_hint and product_pack:
        hint_value, hint_unit = _base_pack(pack_hint)
        product_value, product_unit = _base_pack(product_pack)
        if hint_unit == product_unit and abs(hint_value - product_value) > 1e-6:
            pack_conflict = True
            label = "needs_confirmation"
            reasons.append(
                f"Customer asked for {hint_value:g}{hint_unit}, catalogue pack is "
                f"{product_value:g}{product_unit} — pack size needs confirming."
            )
        elif hint_unit != product_unit:
            reasons.append(
                f"Customer used {hint_value:g}{hint_unit}; pack is sold as "
                f"{product_value:g}{product_unit}."
            )

    if len(ranked) > 1:
        runner_up = ranked[1]
        gap = best.score - runner_up.score
        if gap < margin:
            label = "needs_confirmation"
            reasons.append(
                f"Two candidates are within {gap:.3f} of each other "
                f"({best.name} / {runner_up.name}) — the desk asks which one."
            )

    if best.evidence.get("alias_hits"):
        reasons.append(
            "Alias matched: " + ", ".join(best.evidence["alias_hits"])
        )
    elif best.evidence.get("exact_name"):
        reasons.append("Exact catalogue name in the customer message.")

    if label == "match" and not reasons:
        reasons.append(f"Similarity {best.score:.3f} clears the {match_threshold:.2f} threshold.")

    return Decision(label, best.score, best.product_id, reasons, alternatives, pack_conflict)


def line_quantity(
    quantity: int, pack_hint: tuple[float, str] | None, product_name: str
) -> tuple[int, str | None]:
    """Turn "5 kilo of a 5kg pack" into 1 pack; flag indivisible requests."""
    packing = pack_of(product_name)
    if not pack_hint or not packing:
        return quantity, None

    hint_value, hint_unit = _base_pack(pack_hint)
    product_value, product_unit = _base_pack(packing)
    if hint_unit != product_unit or product_value <= 0:
        return quantity, None

    packs = hint_value / product_value
    if abs(packs - round(packs)) < 1e-6 and round(packs) >= 1:
        return int(round(packs)), None
    return quantity, (
        f"{hint_value:g}{hint_unit} does not divide into {product_value:g}{product_unit} packs."
    )
