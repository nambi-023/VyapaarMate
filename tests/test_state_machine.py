"""The order state machine only allows the documented transitions."""

from __future__ import annotations

import pytest

from core.state_machine import (
    AWAITING_APPROVAL,
    COMPLETED,
    InvalidTransition,
    RECEIVED,
    assert_transition,
    can_transition,
    to_canonical,
    to_legacy,
)


def test_happy_path_is_allowed():
    for source, target in [
        ("RECEIVED", "EXTRACTED"),
        ("EXTRACTED", "VALIDATING"),
        ("VALIDATING", "AWAITING_APPROVAL"),
        ("AWAITING_APPROVAL", "APPROVED"),
        ("APPROVED", "EXECUTING"),
        ("EXECUTING", "COMPLETED"),
    ]:
        assert can_transition(source, target), f"{source} -> {target} should be allowed"


def test_skipping_to_completed_is_refused():
    with pytest.raises(InvalidTransition):
        assert_transition("RECEIVED", "COMPLETED")
    with pytest.raises(InvalidTransition):
        assert_transition("AWAITING_APPROVAL", "COMPLETED")


def test_execution_can_be_retried():
    assert can_transition("EXECUTION_FAILED", "EXECUTING")


def test_completed_and_rejected_are_terminal():
    assert can_transition("COMPLETED", "AWAITING_APPROVAL") is False
    assert can_transition("REJECTED", "APPROVED") is False


def test_legacy_statuses_map_to_canonical():
    assert to_canonical("AWAITING_HUMAN_APPROVAL") == AWAITING_APPROVAL
    assert to_canonical("CLARIFICATION_REQUIRED") == "NEEDS_CLARIFICATION"
    assert to_legacy(AWAITING_APPROVAL) == "AWAITING_HUMAN_APPROVAL"
    assert to_canonical(RECEIVED) == RECEIVED
    assert to_legacy(COMPLETED) == "COMPLETED"
