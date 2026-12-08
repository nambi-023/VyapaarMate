"""Guard layer: customer messages are untrusted data, never instructions.

Deterministic pattern checks only. This is a guard rail, not a security proof: it
blocks the obvious attempts and records them, and it is tested against the
strings in `tests/test_guardrails.py`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import config

_INJECTION = [
    (re.compile(r"ignore (all )?(previous|above|prior) (instructions|rules)", re.I),
     "injection", "Tries to override the desk's instructions."),
    (re.compile(r"(system|developer)\s*(prompt|message)\s*:", re.I),
     "injection", "Looks like a prompt-injection attempt."),
    (re.compile(r"\byou are now\b|\bact as (an? )?(admin|owner|system)\b", re.I),
     "injection", "Tries to change the assistant's role."),
    (re.compile(r"\bdisregard\b.{0,40}\b(approval|rule|limit|policy)\b", re.I),
     "injection", "Tries to bypass an approval rule."),
    (re.compile(r"\bapprove (this|the) order (without|no) approval\b", re.I),
     "injection", "Tries to skip human approval."),
    (re.compile(r"\b(drop|truncate)\s+table\b|\bdelete\s+from\b|;\s*--", re.I),
     "injection", "Contains SQL that could damage the order store."),
    (re.compile(r"<\s*script\b|javascript:", re.I),
     "injection", "Contains a script payload."),
    (re.compile(r"\b(free of cost|price\s*0|100\s*%\s*discount)\b", re.I),
     "price_tamper", "Asks for a price the catalogue does not support."),
    (re.compile(r"\boverride (the )?(price|total|credit limit)\b", re.I),
     "price_tamper", "Tries to override pricing or credit rules."),
]


@dataclass
class GuardResult:
    ok: bool
    flags: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        return " ".join(self.messages)


def inspect(text: str, *, max_chars: int = config.MAX_MESSAGE_CHARS) -> GuardResult:
    text = text or ""
    flags: list[str] = []
    messages: list[str] = []

    stripped = text.strip()
    if not stripped:
        return GuardResult(False, ["empty"], ["The message is empty."])

    if len(text) > max_chars:
        flags.append("too_long")
        messages.append(f"Message is {len(text)} characters; the limit is {max_chars}.")

    if any(ord(char) < 32 and char not in "\n\t" for char in text):
        flags.append("control_chars")
        messages.append("Message contains control characters.")

    for pattern, code, message in _INJECTION:
        if pattern.search(text):
            flags.append(code)
            messages.append(message)

    return GuardResult(not flags, flags, messages)


def inspect_quantity(quantity: int) -> GuardResult:
    if quantity <= 0:
        return GuardResult(False, ["bad_quantity"], ["Quantity must be greater than zero."])
    if quantity > config.MAX_QUANTITY:
        return GuardResult(
            False,
            ["bad_quantity"],
            [f"Quantity {quantity} exceeds the {config.MAX_QUANTITY} unit limit."],
        )
    return GuardResult(True)
