"""Deterministic order extraction: one messy message -> typed line items.

No model call, no network. Numbers come from digits or from a small, explicit
numeral table (Tamil, Tanglish, Hindi). When a message carries no quantity at all
the line is marked `qty_assumed` so the desk can show it in amber instead of
pretending the customer said "1".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from services.language import detect_language

_SPLIT = re.compile(r"[,;\n]|\band\b|\bplus\b|மற்றும்", re.IGNORECASE)
_PACK = re.compile(
    r"(\d+(?:\.\d+)?)\s*(kg|kgs|kilo|kilos|g|gm|gms|gram|grams|ml|l|ltr|litre|liter|litres|liters)\b",
    re.IGNORECASE,
)
PACK_UNIT = {
    "kgs": "kg", "kilo": "kg", "kilos": "kg",
    "gm": "g", "gms": "g", "gram": "g", "grams": "g",
    "l": "litre", "ltr": "litre", "liter": "litre",
    "litres": "litre", "liters": "litre",
}
_NUMBER = re.compile(r"\b(\d+(?:\.\d+)?)\b")

NUMERALS = {
    # Tanglish
    "oru": 1, "rendu": 2, "moonu": 3, "naalu": 4, "aanju": 5, "anju": 5,
    "aaru": 6, "ezhu": 7, "ettu": 8, "onbadhu": 9, "pathu": 10,
    # Tamil script
    "ஒரு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "மூணு": 3,
    "நான்கு": 4, "நாலு": 4, "ஐந்து": 5, "அஞ்சு": 5,
    "ஆறு": 6, "ஏழு": 7, "எட்டு": 8, "ஒன்பது": 9, "பத்து": 10,
    # Hindi (roman) - only unambiguous words
    "ek": 1, "teen": 3, "paanch": 5, "saat": 7, "aath": 8, "nau": 9, "das": 10,
}

# Words that only mean a number when a unit follows ("do kilo cheeni").
_CONTEXTUAL = {"do": 2, "char": 4}

UNITS = {
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg", "கிலோ": "kg",
    "g": "g", "gm": "g", "gms": "g", "gram": "g", "grams": "g", "கிராம்": "g",
    "l": "litre", "ltr": "litre", "litre": "litre", "liter": "litre",
    "litres": "litre", "liters": "litre", "லிட்டர்": "litre",
    "packet": "packet", "packets": "packet", "pack": "packet", "packs": "packet",
    "பாக்கெட்": "packet", "pcs": "packet", "pc": "packet", "piece": "packet",
    "pieces": "packet",
}

FILLER = {
    "venum", "vendum", "anuppunga", "kavali", "chahiye", "chaiye", "bhejo",
    "bhejna", "please", "sir", "madam", "anna", "macha", "kilo", "kilos",
    "packet", "pack", "packets", "packs", "and", "plus", "also", "மற்றும்",
    # Unit words carry no product identity once the quantity is read.
    "kg", "kgs", "g", "gm", "gms", "gram", "grams", "ml",
    "l", "ltr", "litre", "litres", "liter", "liters",
    "pcs", "pc", "piece", "pieces", "கிலோ", "கிராம்", "லிட்டர்", "பாக்கெட்",
}


@dataclass
class Line:
    raw: str
    product_phrase: str
    quantity: int
    qty_assumed: bool
    unit: str | None
    pack_value: float | None
    pack_unit: str | None


@dataclass
class Extraction:
    text: str
    language: str
    lines: list[Line] = field(default_factory=list)
    unparsed: list[str] = field(default_factory=list)

    @property
    def assumed_quantities(self) -> int:
        return sum(1 for line in self.lines if line.qty_assumed)


def _token_number(word: str) -> int | None:
    word = word.strip(".,!?").lower()
    if word in NUMERALS:
        return NUMERALS[word]
    return None


def _parse_segment(segment: str) -> Line | None:
    raw = segment.strip()
    if not raw:
        return None

    lowered = raw.lower()
    quantity = None
    qty_assumed = False
    unit = None
    assumed = False

    pack_match = _PACK.search(lowered)
    pack_value = float(pack_match.group(1)) if pack_match else None
    pack_unit = (
        PACK_UNIT.get(pack_match.group(2).lower(), pack_match.group(2).lower())
        if pack_match
        else None
    )

    number_match = _NUMBER.search(lowered)
    if number_match:
        quantity = int(float(number_match.group(1)))
        span = number_match.span()
    else:
        quantity = None
        span = None
        for word in re.findall(r"[a-zA-Z\u0b80-\u0bff]+", raw):
            value = _token_number(word)
            if value is not None:
                quantity = value
                start = lowered.find(word.lower())
                span = (start, start + len(word))
                break

    if quantity is None:
        for word, value in _CONTEXTUAL.items():
            contextual = re.search(rf"\b{word}\b\s+(kilo|kg|packet|litre|liter|ltr|g)\b", lowered)
            if contextual:
                quantity = value
                span = contextual.span(0)[:1] + (contextual.span(0)[0] + len(word),)
                break

    if quantity is None:
        quantity = 1
        assumed = True

    # Unit immediately after the number, if any.
    if span:
        tail = lowered[span[1]: span[1] + 14]
        unit_match = re.match(r"\s*([a-zA-Z\u0b80-\u0bff]+)", tail)
        if unit_match and unit_match.group(1).lower() in UNITS:
            unit = UNITS[unit_match.group(1).lower()]

    if unit is None and pack_match:
        unit = UNITS.get(pack_unit or "", None)

    phrase = raw
    if span:
        phrase = raw[: span[0]] + " " + raw[span[1]:]
    if pack_match:
        phrase = re.sub(re.escape(pack_match.group(0)), " ", phrase, flags=re.IGNORECASE)
    words = [w for w in phrase.split() if w.lower() not in FILLER]
    phrase = " ".join(words).strip(" ,.-")

    return Line(
        raw=raw,
        product_phrase=phrase,
        quantity=int(quantity),
        qty_assumed=assumed,
        unit=unit,
        pack_value=pack_value,
        pack_unit=pack_unit,
    )


def parse_order(text: str) -> Extraction:
    """Split a customer message into line items. Pure and deterministic."""
    text = (text or "").strip()
    extraction = Extraction(text=text, language=detect_language(text))

    for segment in _SPLIT.split(text):
        if not segment or not segment.strip():
            continue
        line = _parse_segment(segment)
        if line is None:
            continue
        if not line.product_phrase:
            extraction.unparsed.append(segment.strip())
            continue
        extraction.lines.append(line)

    if not extraction.lines and text:
        fallback = _parse_segment(text)
        if fallback and fallback.product_phrase:
            extraction.lines.append(fallback)

    return extraction
