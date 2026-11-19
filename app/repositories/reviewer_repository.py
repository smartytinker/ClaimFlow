"""Reviewer queries and workload aggregation."""

from __future__ import annotations

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, joinedload

from app.models.claim import Claim
from app.models.enums import ClaimStatus
from app.models.reviewer import Reviewer
from app.models.user import User

ACTIVE_REVIEW_STATUSES = (
    ClaimStatus.SUBMITTED,
    ClaimStatus.UNDER_REVIEW,
    ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED,
)


class ReviewerRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, reviewer_id: int) -> Reviewer | None:
        return self.db.get(Reviewer, reviewer_id)

    def get_by_user_id(self, user_id: int) -> Reviewer | None:
        return self.db.scalar(select(Reviewer).where(Reviewer.user_id == user_id))

    def add(self, reviewer: Reviewer) -> None:
        self.db.add(reviewer)

    def list(
        self, *, active_only: bool = False, limit: int = 50, offset: int = 0
    ) -> tuple[list[Reviewer], int]:
        conditions = [Reviewer.is_active.is_(True)] if active_only else []
        total = self.db.scalar(select(func.count(Reviewer.id)).where(*conditions)) or 0
        statement = (
            select(Reviewer)
            .options(joinedload(Reviewer.user))
            .where(*conditions)
            .order_by(Reviewer.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(statement).all()), total

    def workload(
        self, *, active_only: bool = False
    ) -> list[tuple[Reviewer, str, str, int]]:
        """Counts of currently active assigned claims per reviewer in SQL."""
        conditions = [Reviewer.is_active.is_(True)] if active_only else []
        claim_conditions = (
            Claim.assigned_reviewer_id == Reviewer.id,
            Claim.status.in_(ACTIVE_REVIEW_STATUSES),
        )
        statement = (
            select(
                Reviewer,
                User.full_name,
                User.email,
                func.count(Claim.id),
            )
            .join(User, Reviewer.user_id == User.id)
            .outerjoin(Claim, and_(*claim_conditions))
            .where(*conditions)
            .group_by(Reviewer.id, User.full_name, User.email)
            .order_by(func.count(Claim.id).asc(), Reviewer.id.asc())
        )
        return [
            (reviewer, name, email, count)
            for reviewer, name, email, count in self.db.execute(statement).all()
        ]
