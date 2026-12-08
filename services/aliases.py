"""Product aliases (local names, Tamil script, Tanglish, Hindi) for the catalogue.

The alias table lives in `data/aliases.json`. It is authored content, not learned
data: every entry was written by hand for this project and is marked as such in
that file. Aliases feed matching as *evidence* (a small, capped bonus plus a
reason string), never as a replacement for the SIE similarity score.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from config import ALIASES_PATH

_SPACE = re.compile(r"\s+")


def _normalise(text: str) -> str:
    return _SPACE.sub(" ", (text or "").strip().lower())


def load_aliases(path: Path | str = ALIASES_PATH) -> dict[str, list[dict]]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return raw.get("aliases", {})


def alias_hits(text: str, aliases: dict[str, list[dict]] | None = None) -> dict[str, list[str]]:
    """Map SKU -> alias strings found in the message (whole-phrase match)."""
    aliases = aliases if aliases is not None else load_aliases()
    haystack = _normalise(text)
    found: dict[str, list[str]] = {}

    for sku, entries in aliases.items():
        for entry in entries:
            alias = _normalise(entry.get("alias", ""))
            if alias and alias in haystack:
                found.setdefault(sku, []).append(entry["alias"])
    return found
