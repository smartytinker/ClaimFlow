"""Claim queries, including duplicate candidates and report aggregates."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.claim import Claim
from app.models.enums import ClaimStatus, ClaimType

ACTIVE_CLAIM_STATUSES = (
    ClaimStatus.SUBMITTED,
    ClaimStatus.UNDER_REVIEW,
    ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED,
)


class ClaimRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, claim_id: int) -> Claim | None:
        return self.db.get(Claim, claim_id)

    def get_for_update(self, claim_id: int) -> Claim | None:
        """Lock the claim row for the duration of the transaction."""
        return self.db.scalar(
            select(Claim).where(Claim.id == claim_id).with_for_update()
        )

    def add(self, claim: Claim) -> None:
        self.db.add(claim)

    def reference_exists(self, reference: str) -> bool:
        return (
            self.db.scalar(select(Claim.id).where(Claim.claim_reference == reference))
            is not None
        )

    def list(
        self,
        *,
        customer_id: int | None = None,
        reviewer_id: int | None = None,
        status: ClaimStatus | None = None,
        claim_type: ClaimType | None = None,
        policy_id: int | None = None,
        incident_from: date | None = None,
        incident_to: date | None = None,
        submitted_from: datetime | None = None,
        submitted_to: datetime | None = None,
        sort_by: str = "created_at",
        descending: bool = True,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Claim], int]:
        conditions = []
        if customer_id is not None:
            conditions.append(Claim.customer_id == customer_id)
        if reviewer_id is not None:
            conditions.append(Claim.assigned_reviewer_id == reviewer_id)
        if status is not None:
            conditions.append(Claim.status == status)
        if claim_type is not None:
            conditions.append(Claim.claim_type == claim_type)
        if policy_id is not None:
            conditions.append(Claim.policy_id == policy_id)
        if incident_from is not None:
            conditions.append(Claim.incident_date >= incident_from)
        if incident_to is not None:
            conditions.append(Claim.incident_date <= incident_to)
        if submitted_from is not None:
            conditions.append(Claim.submitted_at >= submitted_from)
        if submitted_to is not None:
            conditions.append(Claim.submitted_at < submitted_to)

        total = self.db.scalar(select(func.count(Claim.id)).where(*conditions)) or 0

        sort_column = getattr(Claim, sort_by)
        order = sort_column.desc() if descending else sort_column.asc()
        statement = (
            select(Claim)
            .where(*conditions)
            .order_by(order, Claim.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(statement).all()), total

    def duplicate_candidates(
        self, claim: Claim, *, window_days: int = 90, limit: int = 200
    ) -> list[Claim]:
        """Narrow candidates in SQL before applying exact rules in Python.

        Restricting by customer/policy and an incident-date window keeps the
        candidate set small and lets the composite indexes do the work.
        """
        window_start = claim.incident_date - timedelta(days=window_days)
        window_end = claim.incident_date + timedelta(days=window_days)
        statement = (
            select(Claim)
            .where(
                Claim.id != claim.id,
                Claim.status != ClaimStatus.CANCELLED,
                or_(
                    Claim.policy_id == claim.policy_id,
                    Claim.customer_id == claim.customer_id,
                ),
                Claim.incident_date.between(window_start, window_end),
            )
            .order_by(Claim.created_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(statement).all())

    def count_by_status(
        self,
        *,
        submitted_from: datetime | None = None,
        submitted_to: datetime | None = None,
    ) -> list[tuple[ClaimStatus, int, Decimal]]:
        statement = select(
            Claim.status,
            func.count(Claim.id),
            func.coalesce(func.sum(Claim.claimed_amount), 0),
        )
        if submitted_from is not None:
            statement = statement.where(Claim.submitted_at >= submitted_from)
        if submitted_to is not None:
            statement = statement.where(Claim.submitted_at < submitted_to)
        statement = statement.group_by(Claim.status).order_by(
            func.count(Claim.id).desc()
        )
        return [
            (status, count, total)
            for status, count, total in self.db.execute(statement).all()
        ]

    def count_by_type(
        self,
        *,
        submitted_from: datetime | None = None,
        submitted_to: datetime | None = None,
    ) -> list[tuple[ClaimType, int, Decimal]]:
        statement = select(
            Claim.claim_type,
            func.count(Claim.id),
            func.coalesce(func.sum(Claim.claimed_amount), 0),
        )
        if submitted_from is not None:
            statement = statement.where(Claim.submitted_at >= submitted_from)
        if submitted_to is not None:
            statement = statement.where(Claim.submitted_at < submitted_to)
        statement = statement.group_by(Claim.claim_type).order_by(
            func.count(Claim.id).desc()
        )
        return [
            (claim_type, count, total)
            for claim_type, count, total in self.db.execute(statement).all()
        ]

    def totals(
        self,
        *,
        submitted_from: datetime | None = None,
        submitted_to: datetime | None = None,
    ) -> tuple[int, Decimal, Decimal, int]:
        conditions = []
        if submitted_from is not None:
            conditions.append(Claim.submitted_at >= submitted_from)
        if submitted_to is not None:
            conditions.append(Claim.submitted_at < submitted_to)

        statement = select(
            func.count(Claim.id),
            func.coalesce(func.sum(Claim.claimed_amount), 0),
            func.coalesce(
                func.sum(Claim.approved_amount).filter(
                    Claim.status == ClaimStatus.APPROVED
                ),
                0,
            ),
            func.count(Claim.id).filter(Claim.status.in_(ACTIVE_CLAIM_STATUSES)),
        ).where(*conditions)
        total, claimed, approved, pending = self.db.execute(statement).one()
        return int(total), claimed, approved, int(pending)

    def submissions_by_day(
        self,
        *,
        submitted_from: datetime,
        submitted_to: datetime,
    ) -> list[tuple[date, int, Decimal]]:
        day = func.date(Claim.submitted_at).label("day")
        statement = (
            select(
                day,
                func.count(Claim.id),
                func.coalesce(func.sum(Claim.claimed_amount), 0),
            )
            .where(
                Claim.submitted_at >= submitted_from, Claim.submitted_at < submitted_to
            )
            .group_by(day)
            .order_by(day)
        )
        return [
            (row_day, count, total)
            for row_day, count, total in self.db.execute(statement).all()
        ]
