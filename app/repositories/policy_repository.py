"""Policy queries."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import PolicyStatus, PolicyType
from app.models.policy import Policy


class PolicyRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, policy_id: int) -> Policy | None:
        return self.db.get(Policy, policy_id)

    def get_by_number(self, policy_number: str) -> Policy | None:
        return self.db.scalar(
            select(Policy).where(Policy.policy_number == policy_number)
        )

    def add(self, policy: Policy) -> None:
        self.db.add(policy)

    def list(
        self,
        *,
        customer_id: int | None = None,
        status: PolicyStatus | None = None,
        policy_type: PolicyType | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Policy], int]:
        conditions = []
        if customer_id is not None:
            conditions.append(Policy.customer_id == customer_id)
        if status is not None:
            conditions.append(Policy.status == status)
        if policy_type is not None:
            conditions.append(Policy.policy_type == policy_type)

        total = self.db.scalar(select(func.count(Policy.id)).where(*conditions)) or 0
        statement = (
            select(Policy)
            .where(*conditions)
            .order_by(Policy.created_at.desc(), Policy.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(statement).all()), total
