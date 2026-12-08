"""Language detection and customer-reply language selection.

Deterministic and offline: Tamil script, Devanagari script, romanised Tanglish
markers and romanised Hindi markers. No model call, no translation service.

Claim boundary: this detects the language of an order message well enough to pick
the right reply template and to route alias matching. It is not a general
language-identification system and it is only tested on the messages in
`tests/test_language.py` and `benchmarks/dataset.json`.
"""

from __future__ import annotations

import re

TAMIL = "ta"
HINDI = "hi"
ENGLISH = "en"
TANGLISH = "ta-en"
HINGLISH = "hi-en"

_TAMIL_RANGE = re.compile(r"[\u0b80-\u0bff]")
_DEVANAGARI_RANGE = re.compile(r"[\u0900-\u097f]")
_WORD = re.compile(r"[a-z]+")

# Distinctive romanised Tamil words. Deliberately excludes words that also occur
# in English ("do", "pa" etc.) to avoid false positives.
TANGLISH_MARKERS = {
    "oru", "rendu", "moonu", "naalu", "aanju", "aaru", "ezhu", "ettu",
    "onbadhu", "pathu", "venum", "vendum", "anuppunga", "kavali", "maavu",
    "uppu", "podi", "ennai", "arisi", "sakkarai", "paal", "anna", "macha",
}

# Distinctive romanised Hindi words (avoid "do"/"char" which are ambiguous).
HINDI_MARKERS = {
    "chahiye", "chaiye", "bhejo", "bhejna", "kitna", "kitne", "aata", "namak",
    "cheeni", "chawal", "doodh", "sabun", "tel", "dal", "chai", "paanch",
    "saat", "das",
}


def detect_language(text: str) -> str:
    """Return ta, ta-en, hi, hi-en or en for a customer message."""
    text = text or ""

    if _TAMIL_RANGE.search(text):
        return TAMIL
    if _DEVANAGARI_RANGE.search(text):
        return HINDI

    words = set(_WORD.findall(text.lower()))
    tamil_hits = len(words & TANGLISH_MARKERS)
    hindi_hits = len(words & HINDI_MARKERS)

    if tamil_hits and tamil_hits >= hindi_hits:
        return TANGLISH
    if hindi_hits:
        return HINGLISH
    return ENGLISH


def language_label(code: str) -> str:
    return {
        TAMIL: "Tamil",
        TANGLISH: "Tanglish",
        HINDI: "Hindi",
        HINGLISH: "Hindi (roman)",
        ENGLISH: "English",
    }.get(code, "Unknown")


def reply_language(code: str) -> str:
    """Which reply template to use for a detected input language."""
    if code in (TAMIL, TANGLISH):
        return TAMIL
    if code in (HINDI, HINGLISH):
        return HINDI
    return ENGLISH


def script_of(code: str) -> str:
    return {"ta": "Tamil script", "hi": "Devanagari", "ta-en": "Romanised", "hi-en": "Romanised"}.get(
        code, "Latin script"
    )
