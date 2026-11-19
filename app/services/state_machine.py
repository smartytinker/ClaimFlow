"""Pure claim state machine.

Keeping transitions in one table makes the workflow testable and prevents
scattered status checks in route handlers or services.
"""

from app.core.exceptions import InvalidTransitionError
from app.models.enums import ClaimStatus

ALLOWED_TRANSITIONS: dict[ClaimStatus, frozenset[ClaimStatus]] = {
    ClaimStatus.SUBMITTED: frozenset({ClaimStatus.UNDER_REVIEW, ClaimStatus.CANCELLED}),
    ClaimStatus.UNDER_REVIEW: frozenset(
        {
            ClaimStatus.APPROVED,
            ClaimStatus.REJECTED,
            ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED,
            ClaimStatus.CANCELLED,
        }
    ),
    ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED: frozenset(
        {ClaimStatus.UNDER_REVIEW, ClaimStatus.CANCELLED}
    ),
    ClaimStatus.APPROVED: frozenset(),
    ClaimStatus.REJECTED: frozenset(),
    ClaimStatus.CANCELLED: frozenset(),
}

TERMINAL_STATUSES = frozenset(
    {
        ClaimStatus.APPROVED,
        ClaimStatus.REJECTED,
        ClaimStatus.CANCELLED,
    }
)


def allowed_targets(status: ClaimStatus) -> frozenset[ClaimStatus]:
    return ALLOWED_TRANSITIONS[status]


def validate_transition(current: ClaimStatus, target: ClaimStatus) -> None:
    if target not in ALLOWED_TRANSITIONS[current]:
        targets = sorted(item.value for item in ALLOWED_TRANSITIONS[current])
        if targets:
            raise InvalidTransitionError(
                f"Cannot transition from {current.value} to {target.value}. "
                f"Allowed targets: {', '.join(targets)}."
            )
        raise InvalidTransitionError(
            f"Claim is in terminal status {current.value} and cannot be transitioned."
        )
