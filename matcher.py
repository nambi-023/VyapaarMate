"""SIE product matcher.

Thin adapter kept for backwards compatibility: `match_product(text)` returns
`(DECISION, ranked)` exactly as before, and `MODEL` / `client` remain available.
The work now lives in `services.sie_client` (cache, retry, latency, fallback),
`services.matching` (retrieval + evidence + the four decision rules) and
`services.aliases` (local names).

DECISION is MATCH / CONFIRM / CLARIFY, mapped from the richer labels
match / needs_confirmation / abstain.
"""

from __future__ import annotations

import json
from pathlib import Path

import config
from services.aliases import load_aliases
from services.matching import Candidate, candidates, decide
from services.sie_client import default_embedder

MODEL = config.SIE_MODEL
BASE_URL = config.SIE_BASE_URL

embedder = default_embedder()
aliases = load_aliases()

with open(Path(config.CATALOGUE_PATH), "r", encoding="utf-8") as file:
    products = json.load(file)

# Kept for compatibility with callers/tests that inspect the underlying SDK client.
client = embedder.client

LABEL_TO_DECISION = {
    "match": "MATCH",
    "needs_confirmation": "CONFIRM",
    "abstain": "CLARIFY",
}


def ranked_matches(text: str, top_k: int | None = None) -> list[Candidate]:
    return candidates(
        text,
        products,
        embedder=embedder,
        aliases=aliases,
        top_k=top_k or len(products),
        # the whole message is the context: a bare local name stays ambiguous
        context=text,
    )


def match_product(text: str) -> tuple[str, list[dict]]:
    ranked = ranked_matches(text)
    decision = decide(ranked)
    payload = [
        {
            "id": candidate.product_id,
            "name": candidate.name,
            "price": candidate.price,
            "stock": candidate.stock,
            "confidence": candidate.score,
            "evidence": candidate.evidence,
        }
        for candidate in ranked
    ]
    return LABEL_TO_DECISION.get(decision.label, "CLARIFY"), payload


if __name__ == "__main__":
    query = input("\nEnter customer product request: ")
    decision, matches = match_product(query)
    print("\nAgent decision:", decision)
    print("\nTop matches:")
    for item in matches[:3]:
        print(f'{item["name"]} | Similarity: {item["confidence"]} | Stock: {item["stock"]}')
