"""Claim submission, retrieval, updates and duplicate flagging."""

import secrets
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    ForbiddenError,
    NotFoundError,
)
from app.models.claim import Claim
from app.models.claim_status_history import ClaimStatusHistory
from app.models.customer import Customer
from app.models.enums import (
    AuditAction,
    ClaimStatus,
    ClaimType,
    PolicyStatus,
    UserRole,
)
from app.models.policy import Policy
from app.models.user import User
from app.repositories.claim_repository import ClaimRepository
from app.repositories.customer_repository import CustomerRepository
from app.repositories.policy_repository import PolicyRepository
from app.repositories.reviewer_repository import ReviewerRepository
from app.schemas.claim import ClaimCreate, ClaimUpdate
from app.services.audit_service import AuditService
from app.services.duplicate_detection import (
    DuplicateDetectionService,
    DuplicateResult,
)
from app.services.state_machine import TERMINAL_STATUSES
from app.utils.dates import start_of_day, start_of_next_day
from app.utils.time import utcnow


class ClaimService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.claims = ClaimRepository(db)
        self.customers = CustomerRepository(db)
        self.policies = PolicyRepository(db)
        self.reviewers = ReviewerRepository(db)
        self.audit = AuditService(db)
        self.duplicates = DuplicateDetectionService(db)

    # ------------------------------------------------------------------ create
    def create(self, *, actor: User, payload: ClaimCreate) -> Claim:
        customer = self._resolve_customer(actor, payload.customer_id)
        policy = self._get_policy(payload.policy_id)
        self._validate_claim_against_policy(
            customer=customer,
            policy=policy,
            incident_date=payload.incident_date,
        )

        claim = Claim(
            customer_id=customer.id,
            policy_id=policy.id,
            claim_reference=self._generate_reference(),
            claim_type=payload.claim_type,
            description=payload.description,
            claimed_amount=payload.claimed_amount,
            incident_date=payload.incident_date,
            submitted_at=utcnow(),
            status=ClaimStatus.SUBMITTED,
        )
        self.claims.add(claim)

        try:
            self.db.flush()
            self.db.add(
                ClaimStatusHistory(
                    claim_id=claim.id,
                    from_status=None,
                    to_status=ClaimStatus.SUBMITTED,
                    changed_by_id=actor.id,
                    reason="Claim submitted",
                )
            )
            result = self.duplicates.flag(claim)
            self.audit.record(
                actor_id=actor.id,
                action=AuditAction.CLAIM_CREATED,
                entity_type="CLAIM",
                entity_id=claim.id,
                new_values={
                    "claim_reference": claim.claim_reference,
                    "customer_id": claim.customer_id,
                    "policy_id": claim.policy_id,
                    "claim_type": claim.claim_type,
                    "claimed_amount": claim.claimed_amount,
                    "incident_date": claim.incident_date,
                    "status": claim.status,
                    "duplicate_flag": result.possible_duplicate,
                    "duplicate_risk_score": result.risk_score,
                },
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "Claim could not be created due to a reference collision; retry."
            ) from exc

        self.db.refresh(claim)
        return claim

    def _resolve_customer(self, actor: User, requested_id: int | None) -> Customer:
        if actor.role == UserRole.CUSTOMER:
            customer = self.customers.get_by_user_id(actor.id)
            if customer is None:
                raise ForbiddenError(
                    "No customer profile is associated with this account."
                )
            if requested_id is not None and requested_id != customer.id:
                raise ForbiddenError("You may only submit claims for yourself.")
            return customer

        if actor.role == UserRole.ADMIN:
            if requested_id is None:
                raise DomainValidationError(
                    "customer_id is required when an admin submits a claim."
                )
            customer = self.customers.get(requested_id)
            if customer is None:
                raise NotFoundError("Customer not found.")
            return customer

        raise ForbiddenError("Only customers and admins can create claims.")

    def _get_policy(self, policy_id: int) -> Policy:
        policy = self.policies.get(policy_id)
        if policy is None:
            raise NotFoundError("Policy not found.")
        return policy

    def _validate_claim_against_policy(
        self, *, customer: Customer, policy: Policy, incident_date: date
    ) -> None:
        if policy.customer_id != customer.id:
            raise DomainValidationError("Policy does not belong to this customer.")
        if policy.status != PolicyStatus.ACTIVE:
            raise DomainValidationError("Policy is not active.")
        if incident_date < policy.start_date or incident_date > policy.expiry_date:
            raise DomainValidationError(
                "Incident date must fall within the policy coverage period."
            )
        if incident_date > datetime.now(UTC).date():
            raise DomainValidationError("Incident date cannot be in the future.")

    def _generate_reference(self) -> str:
        for _ in range(5):
            reference = f"CLM-{datetime.now(UTC):%Y%m%d}-{secrets.token_hex(4).upper()}"
            if not self.claims.reference_exists(reference):
                return reference
        raise ConflictError("Could not generate a unique claim reference.")

    # -------------------------------------------------------------------- read
    def get_for_actor(self, claim_id: int, actor: User) -> Claim:
        claim = self.claims.get(claim_id)
        if claim is None:
            raise NotFoundError("Claim not found.")
        self._ensure_can_view(claim, actor)
        return claim

    def _ensure_can_view(self, claim: Claim, actor: User) -> None:
        if actor.role == UserRole.ADMIN:
            return
        if actor.role == UserRole.REVIEWER:
            reviewer = self.reviewers.get_by_user_id(actor.id)
            if (
                reviewer is None
                or not reviewer.is_active
                or claim.assigned_reviewer_id != reviewer.id
            ):
                raise ForbiddenError("You may only view claims assigned to you.")
            return
        customer = self.customers.get_by_user_id(actor.id)
        if customer is None or claim.customer_id != customer.id:
            raise ForbiddenError("You may only view your own claims.")

    def list_for_actor(
        self,
        *,
        actor: User,
        customer_id: int | None,
        reviewer_id: int | None,
        status: ClaimStatus | None,
        claim_type: ClaimType | None,
        policy_id: int | None,
        incident_from: date | None,
        incident_to: date | None,
        submitted_from: date | None,
        submitted_to: date | None,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> tuple[list[Claim], int]:
        if actor.role == UserRole.CUSTOMER:
            customer = self.customers.get_by_user_id(actor.id)
            if customer is None:
                return [], 0
            customer_id = customer.id
            reviewer_id = None
        elif actor.role == UserRole.REVIEWER:
            reviewer = self.reviewers.get_by_user_id(actor.id)
            if reviewer is None or not reviewer.is_active:
                raise ForbiddenError(
                    "No active reviewer profile is associated with this account."
                )
            reviewer_id = reviewer.id
        elif actor.role != UserRole.ADMIN:
            raise ForbiddenError("Unsupported role.")

        return self.claims.list(
            customer_id=customer_id,
            reviewer_id=reviewer_id,
            status=status,
            claim_type=claim_type,
            policy_id=policy_id,
            incident_from=incident_from,
            incident_to=incident_to,
            submitted_from=start_of_day(submitted_from) if submitted_from else None,
            submitted_to=start_of_next_day(submitted_to) if submitted_to else None,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )

    def list_for_reviewer(
        self,
        *,
        actor: User,
        reviewer_id: int,
        status: ClaimStatus | None,
        claim_type: ClaimType | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Claim], int]:
        if actor.role == UserRole.REVIEWER:
            own = self.reviewers.get_by_user_id(actor.id)
            if own is None or not own.is_active or own.id != reviewer_id:
                raise ForbiddenError("You may only view your own assigned claims.")
        elif actor.role != UserRole.ADMIN:
            raise ForbiddenError("You may not view this reviewer's claims.")
        elif self.reviewers.get(reviewer_id) is None:
            raise NotFoundError("Reviewer not found.")

        return self.claims.list(
            reviewer_id=reviewer_id,
            status=status,
            claim_type=claim_type,
            sort_by="created_at",
            descending=True,
            limit=limit,
            offset=offset,
        )

    def history_for_actor(self, claim_id: int, actor: User) -> list[ClaimStatusHistory]:
        claim = self.get_for_actor(claim_id, actor)
        return list(claim.status_history)

    def duplicates_for_actor(self, claim_id: int, actor: User) -> DuplicateResult:
        claim = self.get_for_actor(claim_id, actor)
        return self.duplicates.detect(claim)

    # ------------------------------------------------------------------ update
    def update(self, *, claim_id: int, actor: User, payload: ClaimUpdate) -> Claim:
        claim = self.claims.get(claim_id)
        if claim is None:
            raise NotFoundError("Claim not found.")
        self._ensure_can_update(claim, actor)

        if claim.status in TERMINAL_STATUSES:
            raise ConflictError("Closed claims cannot be modified.")

        changes: dict[str, Any] = payload.model_dump(exclude_unset=True)
        incident_date = changes.get("incident_date", claim.incident_date)
        if "incident_date" in changes:
            self._validate_claim_against_policy(
                customer=claim.customer,
                policy=claim.policy,
                incident_date=incident_date,
            )

        old_values = {
            key: getattr(claim, key)
            for key in changes
            if key in {"claim_type", "description", "claimed_amount", "incident_date"}
        }
        for key, value in changes.items():
            setattr(claim, key, value)

        result = self.duplicates.flag(claim)
        self.audit.record(
            actor_id=actor.id,
            action=AuditAction.CLAIM_UPDATED,
            entity_type="CLAIM",
            entity_id=claim.id,
            old_values=old_values,
            new_values={**changes, "duplicate_risk_score": result.risk_score},
        )
        self.db.commit()
        self.db.refresh(claim)
        return claim

    def _ensure_can_update(self, claim: Claim, actor: User) -> None:
        if actor.role == UserRole.ADMIN:
            return
        if actor.role == UserRole.REVIEWER:
            raise ForbiddenError(
                "Reviewers process claims through workflow transitions, not edits."
            )
        customer = self.customers.get_by_user_id(actor.id)
        if customer is None or claim.customer_id != customer.id:
            raise ForbiddenError("You may only update your own claims.")
        if claim.status != ClaimStatus.SUBMITTED:
            raise ForbiddenError("Claims can only be edited before review has started.")
