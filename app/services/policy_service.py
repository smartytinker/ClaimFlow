"""Policy business logic and access scoping."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    ForbiddenError,
    NotFoundError,
)
from app.models.enums import AuditAction, PolicyStatus, PolicyType, UserRole
from app.models.policy import Policy
from app.models.user import User
from app.repositories.customer_repository import CustomerRepository
from app.repositories.policy_repository import PolicyRepository
from app.schemas.policy import PolicyCreate, PolicyUpdate
from app.services.audit_service import AuditService


class PolicyService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.policies = PolicyRepository(db)
        self.customers = CustomerRepository(db)
        self.audit = AuditService(db)

    def create(self, *, actor: User, payload: PolicyCreate) -> Policy:
        customer = self.customers.get(payload.customer_id)
        if customer is None:
            raise NotFoundError("Customer not found.")
        if self.policies.get_by_number(payload.policy_number):
            raise ConflictError("A policy with this number already exists.")
        if payload.expiry_date <= payload.start_date:
            raise DomainValidationError("Expiry date must be later than start date.")

        policy = Policy(
            customer_id=customer.id,
            policy_number=payload.policy_number,
            policy_type=payload.policy_type,
            coverage_amount=payload.coverage_amount,
            start_date=payload.start_date,
            expiry_date=payload.expiry_date,
            status=payload.status,
        )
        self.policies.add(policy)
        try:
            self.db.flush()
            self.audit.record(
                actor_id=actor.id,
                action=AuditAction.POLICY_CREATED,
                entity_type="POLICY",
                entity_id=policy.id,
                new_values={
                    "customer_id": policy.customer_id,
                    "policy_number": policy.policy_number,
                    "policy_type": policy.policy_type,
                    "coverage_amount": policy.coverage_amount,
                    "start_date": policy.start_date,
                    "expiry_date": policy.expiry_date,
                    "status": policy.status,
                },
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("A policy with this number already exists.") from exc

        self.db.refresh(policy)
        return policy

    def get_for_actor(self, policy_id: int, actor: User) -> Policy:
        policy = self.policies.get(policy_id)
        if policy is None:
            raise NotFoundError("Policy not found.")
        if actor.role == UserRole.CUSTOMER and policy.customer.user_id != actor.id:
            raise ForbiddenError("You may only access your own policies.")
        return policy

    def list_for_actor(
        self,
        *,
        actor: User,
        customer_id: int | None,
        status: PolicyStatus | None,
        policy_type: PolicyType | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Policy], int]:
        if actor.role == UserRole.CUSTOMER:
            customer = self.customers.get_by_user_id(actor.id)
            if customer is None:
                return [], 0
            customer_id = customer.id
        return self.policies.list(
            customer_id=customer_id,
            status=status,
            policy_type=policy_type,
            limit=limit,
            offset=offset,
        )

    def update(self, *, actor: User, policy_id: int, payload: PolicyUpdate) -> Policy:
        policy = self.policies.get(policy_id)
        if policy is None:
            raise NotFoundError("Policy not found.")

        changes = payload.model_dump(exclude_unset=True)
        if "policy_number" in changes:
            existing = self.policies.get_by_number(changes["policy_number"])
            if existing is not None and existing.id != policy.id:
                raise ConflictError("A policy with this number already exists.")

        start_date = changes.get("start_date", policy.start_date)
        expiry_date = changes.get("expiry_date", policy.expiry_date)
        if expiry_date <= start_date:
            raise DomainValidationError("Expiry date must be later than start date.")

        old_values = {key: getattr(policy, key) for key in changes}
        for key, value in changes.items():
            setattr(policy, key, value)

        self.audit.record(
            actor_id=actor.id,
            action=AuditAction.POLICY_UPDATED,
            entity_type="POLICY",
            entity_id=policy.id,
            old_values=old_values,
            new_values=changes,
        )
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("A policy with this number already exists.") from exc

        self.db.refresh(policy)
        return policy
