"""Order state machine.

Statuses are only ever changed through `assert_transition`, so an order cannot
jump from RECEIVED to COMPLETED. The legacy UI statuses used by the engine are
mapped onto these canonical states at the persistence boundary.
"""

from __future__ import annotations

RECEIVED = "RECEIVED"
EXTRACTED = "EXTRACTED"
NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
VALIDATING = "VALIDATING"
ON_HOLD = "ON_HOLD"
AWAITING_APPROVAL = "AWAITING_APPROVAL"
APPROVED = "APPROVED"
REJECTED = "REJECTED"
EXECUTING = "EXECUTING"
COMPLETED = "COMPLETED"
EXECUTION_FAILED = "EXECUTION_FAILED"
# A completed order can still be cancelled and its stock returned. This is a
# compensating action, not a way back into the approval flow.
CANCELLED = "CANCELLED"

STATES = [
    RECEIVED,
    EXTRACTED,
    NEEDS_CLARIFICATION,
    VALIDATING,
    ON_HOLD,
    AWAITING_APPROVAL,
    APPROVED,
    REJECTED,
    EXECUTING,
    COMPLETED,
    EXECUTION_FAILED,
    CANCELLED,
]

TERMINAL = {COMPLETED, REJECTED, CANCELLED}

ALLOWED: dict[str, set[str]] = {
    RECEIVED: {EXTRACTED, REJECTED},
    EXTRACTED: {NEEDS_CLARIFICATION, VALIDATING, REJECTED},
    NEEDS_CLARIFICATION: {EXTRACTED, REJECTED},
    VALIDATING: {ON_HOLD, AWAITING_APPROVAL, NEEDS_CLARIFICATION, REJECTED},
    ON_HOLD: {VALIDATING, REJECTED},
    AWAITING_APPROVAL: {APPROVED, REJECTED},
    APPROVED: {EXECUTING},
    EXECUTING: {COMPLETED, EXECUTION_FAILED},
    EXECUTION_FAILED: {EXECUTING},
    COMPLETED: {CANCELLED},
    REJECTED: set(),
    CANCELLED: set(),
}

# Engine/UI statuses -> canonical storage status.
LEGACY_TO_CANONICAL = {
    "AWAITING_HUMAN_APPROVAL": AWAITING_APPROVAL,
    "CUSTOMER_CONFIRMATION_REQUIRED": NEEDS_CLARIFICATION,
    "CLARIFICATION_REQUIRED": NEEDS_CLARIFICATION,
    "ON_HOLD": ON_HOLD,
    "REJECTED": REJECTED,
    "COMPLETED": COMPLETED,
    "CANCELLED": CANCELLED,
    "PENDING": RECEIVED,
}

CANONICAL_TO_LEGACY = {
    AWAITING_APPROVAL: "AWAITING_HUMAN_APPROVAL",
    NEEDS_CLARIFICATION: "CLARIFICATION_REQUIRED",
    ON_HOLD: "ON_HOLD",
    REJECTED: "REJECTED",
    COMPLETED: "COMPLETED",
    RECEIVED: "PENDING",
    VALIDATING: "VALIDATING",
    CANCELLED: "CANCELLED",
}


class InvalidTransition(ValueError):
    """Raised when an order would skip a state."""


def to_canonical(status: str) -> str:
    return LEGACY_TO_CANONICAL.get(status, status)


def to_legacy(status: str) -> str:
    return CANONICAL_TO_LEGACY.get(status, status)


def can_transition(source: str, target: str) -> bool:
    return target in ALLOWED.get(to_canonical(source), set())


def assert_transition(source: str, target: str) -> None:
    if not can_transition(source, target):
        raise InvalidTransition(f"{to_canonical(source)} -> {to_canonical(target)} is not allowed")
