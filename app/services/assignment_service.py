"""Reviewer assignment, reassignment and workload selection."""

from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    ForbiddenError,
    NotFoundError,
)
from app.models.claim import Claim
from app.models.claim_assignment import ClaimAssignment
from app.models.enums import AuditAction, UserRole
from app.models.reviewer import Reviewer
from app.models.user import User
from app.repositories.assignment_repository import AssignmentRepository
from app.repositories.claim_repository import ClaimRepository
from app.repositories.reviewer_repository import ReviewerRepository
from app.services.audit_service import AuditService
from app.services.state_machine import TERMINAL_STATUSES
from app.utils.time import utcnow


class AssignmentService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.claims = ClaimRepository(db)
        self.reviewers = ReviewerRepository(db)
        self.assignments = AssignmentRepository(db)
        self.audit = AuditService(db)

    def assign(
        self,
        *,
        actor: User,
        claim_id: int,
        reviewer_id: int | None,
        reason: str | None,
    ) -> Claim:
        claim = self.claims.get_for_update(claim_id)
        if claim is None:
            raise NotFoundError("Claim not found.")
        if claim.status in TERMINAL_STATUSES:
            raise ConflictError("Closed claims cannot be assigned or reassigned.")

        reviewer = (
            self._select_reviewer(
                claim=claim, exclude_reviewer_id=claim.assigned_reviewer_id
            )
            if reviewer_id is None
            else self._get_active_reviewer(reviewer_id)
        )

        if claim.assigned_reviewer_id == reviewer.id:
            raise ConflictError("Claim is already assigned to this reviewer.")

        previous_reviewer_id = claim.assigned_reviewer_id
        now = utcnow()

        open_assignment = self.assignments.get_open_for_claim(claim.id)
        if open_assignment is not None:
            open_assignment.unassigned_at = now
            open_assignment.reason = reason

        self.assignments.add(
            ClaimAssignment(
                claim_id=claim.id,
                reviewer_id=reviewer.id,
                assigned_by_id=actor.id,
                assigned_at=now,
                reason=reason,
            )
        )
        claim.assigned_reviewer_id = reviewer.id

        self.audit.record(
            actor_id=actor.id,
            action=(
                AuditAction.CLAIM_REASSIGNED
                if previous_reviewer_id is not None
                else AuditAction.CLAIM_ASSIGNED
            ),
            entity_type="CLAIM",
            entity_id=claim.id,
            old_values={"assigned_reviewer_id": previous_reviewer_id},
            new_values={"assigned_reviewer_id": reviewer.id},
            reason=reason,
        )
        self.db.commit()
        self.db.refresh(claim)
        return claim

    def _get_active_reviewer(self, reviewer_id: int) -> Reviewer:
        reviewer = self.reviewers.get(reviewer_id)
        if reviewer is None:
            raise NotFoundError("Reviewer not found.")
        if not reviewer.is_active:
            raise DomainValidationError("Reviewer is inactive.")
        if not reviewer.user.is_active:
            raise DomainValidationError("Reviewer account is inactive.")
        return reviewer

    def _select_reviewer(
        self, *, claim: Claim, exclude_reviewer_id: int | None
    ) -> Reviewer:
        """Least-loaded active reviewer with reviewer id as tie-breaker.

        Workload is computed in SQL. Candidates are already ordered by
        ``count(active claims) ASC, reviewer.id ASC``.
        """
        workload = self.reviewers.workload(active_only=True)
        for reviewer, _name, _email, _count in workload:
            if reviewer.id != exclude_reviewer_id and reviewer.user.is_active:
                return reviewer
        raise ConflictError("No eligible active reviewer is available.")

    def workload(self, *, active_only: bool) -> list[tuple[Reviewer, str, str, int]]:
        return self.reviewers.workload(active_only=active_only)

    def history_for_actor(self, claim_id: int, actor: User) -> list[ClaimAssignment]:
        if actor.role != UserRole.ADMIN:
            raise ForbiddenError("Only administrators can view assignment history.")
        claim = self.claims.get(claim_id)
        if claim is None:
            raise NotFoundError("Claim not found.")
        return self.assignments.list_for_claim(claim.id)
