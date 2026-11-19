"""Transaction-safe claim workflow transitions."""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import (
    DomainValidationError,
    ForbiddenError,
    NotFoundError,
)
from app.models.claim import Claim
from app.models.claim_status_history import ClaimStatusHistory
from app.models.enums import AuditAction, ClaimStatus, UserRole
from app.models.user import User
from app.repositories.claim_repository import ClaimRepository
from app.repositories.customer_repository import CustomerRepository
from app.repositories.reviewer_repository import ReviewerRepository
from app.schemas.claim import ClaimTransitionRequest
from app.services.audit_service import AuditService
from app.services.state_machine import validate_transition
from app.utils.time import utcnow

REASON_REQUIRED = frozenset(
    {
        ClaimStatus.REJECTED,
        ClaimStatus.CANCELLED,
        ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED,
    }
)

AUDIT_ACTIONS = {
    ClaimStatus.APPROVED: AuditAction.CLAIM_APPROVED,
    ClaimStatus.REJECTED: AuditAction.CLAIM_REJECTED,
    ClaimStatus.CANCELLED: AuditAction.CLAIM_CANCELLED,
}


class WorkflowService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.claims = ClaimRepository(db)
        self.customers = CustomerRepository(db)
        self.reviewers = ReviewerRepository(db)
        self.audit = AuditService(db)

    def transition(
        self, *, claim_id: int, actor: User, payload: ClaimTransitionRequest
    ) -> Claim:
        claim = self.claims.get_for_update(claim_id)
        if claim is None:
            raise NotFoundError("Claim not found.")

        from_status = claim.status
        target = payload.to_status
        previous_approved_amount = claim.approved_amount

        validate_transition(from_status, target)
        self._authorize(claim, actor, target)
        reason = (payload.reason or "").strip() or None

        if target in REASON_REQUIRED and reason is None:
            raise DomainValidationError(
                f"A reason is required when moving a claim to {target.value}."
            )

        if target == ClaimStatus.APPROVED:
            self._apply_approval(claim, payload.approved_amount)
        elif payload.approved_amount is not None:
            raise DomainValidationError(
                "approved_amount is only valid when approving a claim."
            )

        claim.status = target
        if target != ClaimStatus.APPROVED:
            claim.approved_amount = None

        history = ClaimStatusHistory(
            claim_id=claim.id,
            from_status=from_status,
            to_status=target,
            changed_by_id=actor.id,
            changed_at=utcnow(),
            reason=reason,
        )
        self.db.add(history)

        self.audit.record(
            actor_id=actor.id,
            action=AUDIT_ACTIONS.get(target, AuditAction.CLAIM_STATUS_CHANGED),
            entity_type="CLAIM",
            entity_id=claim.id,
            old_values={
                "status": from_status,
                "approved_amount": (
                    str(previous_approved_amount)
                    if previous_approved_amount is not None
                    else None
                ),
            },
            new_values={
                "status": target,
                "approved_amount": (
                    str(claim.approved_amount)
                    if target == ClaimStatus.APPROVED
                    else None
                ),
            },
            reason=reason,
        )
        self.db.commit()
        self.db.refresh(claim)
        return claim

    def _apply_approval(self, claim: Claim, approved_amount: Decimal | None) -> None:
        amount = (
            approved_amount if approved_amount is not None else claim.claimed_amount
        )
        if amount > claim.claimed_amount:
            raise DomainValidationError(
                "Approved amount cannot exceed the claimed amount."
            )
        claim.approved_amount = amount

    def _authorize(self, claim: Claim, actor: User, target: ClaimStatus) -> None:
        if actor.role == UserRole.ADMIN:
            return

        if actor.role == UserRole.REVIEWER:
            reviewer = self.reviewers.get_by_user_id(actor.id)
            if (
                reviewer is None
                or not reviewer.is_active
                or claim.assigned_reviewer_id != reviewer.id
            ):
                raise ForbiddenError(
                    "Only the assigned, active reviewer can process this claim."
                )
            if target == ClaimStatus.CANCELLED:
                raise ForbiddenError("Only administrators can cancel a claim.")
            return

        customer = self.customers.get_by_user_id(actor.id)
        if customer is None or claim.customer_id != customer.id:
            raise ForbiddenError("You may only act on your own claims.")
        if target != ClaimStatus.CANCELLED:
            raise ForbiddenError(
                "Customers may only cancel their own submitted claims."
            )
        if claim.status != ClaimStatus.SUBMITTED:
            raise ForbiddenError(
                "Customers can only cancel claims that have not entered review."
            )
