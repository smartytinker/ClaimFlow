"""Unit tests for the claim state machine."""

import pytest

from app.core.exceptions import InvalidTransitionError
from app.models.enums import ClaimStatus
from app.services.state_machine import allowed_targets, validate_transition


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (ClaimStatus.SUBMITTED, ClaimStatus.UNDER_REVIEW),
        (ClaimStatus.SUBMITTED, ClaimStatus.CANCELLED),
        (ClaimStatus.UNDER_REVIEW, ClaimStatus.APPROVED),
        (ClaimStatus.UNDER_REVIEW, ClaimStatus.REJECTED),
        (ClaimStatus.UNDER_REVIEW, ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED),
        (ClaimStatus.UNDER_REVIEW, ClaimStatus.CANCELLED),
        (
            ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED,
            ClaimStatus.UNDER_REVIEW,
        ),
        (
            ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED,
            ClaimStatus.CANCELLED,
        ),
    ],
)
def test_valid_transitions_are_allowed(current, target) -> None:
    validate_transition(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (ClaimStatus.SUBMITTED, ClaimStatus.APPROVED),
        (ClaimStatus.SUBMITTED, ClaimStatus.REJECTED),
        (ClaimStatus.APPROVED, ClaimStatus.UNDER_REVIEW),
        (ClaimStatus.REJECTED, ClaimStatus.UNDER_REVIEW),
        (ClaimStatus.CANCELLED, ClaimStatus.UNDER_REVIEW),
        (ClaimStatus.UNDER_REVIEW, ClaimStatus.SUBMITTED),
    ],
)
def test_invalid_transitions_are_rejected(current, target) -> None:
    with pytest.raises(InvalidTransitionError):
        validate_transition(current, target)


def test_terminal_states_have_no_targets() -> None:
    for status in (
        ClaimStatus.APPROVED,
        ClaimStatus.REJECTED,
        ClaimStatus.CANCELLED,
    ):
        assert allowed_targets(status) == frozenset()


def test_error_message_lists_allowed_targets() -> None:
    with pytest.raises(InvalidTransitionError) as exc_info:
        validate_transition(ClaimStatus.SUBMITTED, ClaimStatus.APPROVED)

    assert "SUBMITTED" in str(exc_info.value)
    assert "UNDER_REVIEW" in str(exc_info.value)
