"""Operational reporting backed by SQL aggregation."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import DomainValidationError
from app.models.enums import ClaimStatus, ClaimType
from app.repositories.claim_repository import ClaimRepository
from app.repositories.reviewer_repository import ReviewerRepository
from app.schemas.report import (
    DailySubmissionReport,
    OverviewReport,
    ReviewerWorkloadReport,
    StatusBreakdown,
    TypeBreakdown,
)
from app.utils.dates import start_of_day, start_of_next_day


class ReportService:
    def __init__(self, db: Session) -> None:
        self.claims = ClaimRepository(db)
        self.reviewers = ReviewerRepository(db)

    @staticmethod
    def _bounds(
        date_from: date | None, date_to: date | None
    ) -> tuple[datetime | None, datetime | None]:
        if date_from is not None and date_to is not None and date_from > date_to:
            raise DomainValidationError("date_from must not be after date_to.")
        return (
            start_of_day(date_from) if date_from else None,
            start_of_next_day(date_to) if date_to else None,
        )

    def overview(
        self, *, date_from: date | None, date_to: date | None
    ) -> OverviewReport:
        start, end = self._bounds(date_from, date_to)
        total, claimed, approved, pending = self.claims.totals(
            submitted_from=start, submitted_to=end
        )
        return OverviewReport(
            total_claims=total,
            total_claimed_amount=claimed,
            total_approved_amount=approved,
            pending_claims=pending,
            date_from=date_from,
            date_to=date_to,
        )

    def claims_by_status(
        self, *, date_from: date | None, date_to: date | None
    ) -> list[StatusBreakdown]:
        start, end = self._bounds(date_from, date_to)
        rows = {
            status: (count, amount)
            for status, count, amount in self.claims.count_by_status(
                submitted_from=start, submitted_to=end
            )
        }
        return [
            StatusBreakdown(
                status=status,
                claims=rows.get(status, (0, Decimal("0.00")))[0],
                claimed_amount=rows.get(status, (0, Decimal("0.00")))[1],
            )
            for status in ClaimStatus
        ]

    def claims_by_type(
        self, *, date_from: date | None, date_to: date | None
    ) -> list[TypeBreakdown]:
        start, end = self._bounds(date_from, date_to)
        rows = {
            claim_type: (count, amount)
            for claim_type, count, amount in self.claims.count_by_type(
                submitted_from=start, submitted_to=end
            )
        }
        return [
            TypeBreakdown(
                claim_type=claim_type,
                claims=rows.get(claim_type, (0, Decimal("0.00")))[0],
                claimed_amount=rows.get(claim_type, (0, Decimal("0.00")))[1],
            )
            for claim_type in ClaimType
        ]

    def reviewer_workload(self) -> list[ReviewerWorkloadReport]:
        rows = self.reviewers.workload(active_only=False)
        workload = [
            ReviewerWorkloadReport(
                reviewer_id=reviewer.id,
                full_name=name,
                email=email,
                is_active=reviewer.is_active,
                active_claims=count,
            )
            for reviewer, name, email, count in rows
        ]
        workload.sort(key=lambda item: (-item.active_claims, item.reviewer_id))
        return workload

    def submissions_by_day(
        self, *, date_from: date | None, date_to: date | None
    ) -> list[DailySubmissionReport]:
        today = datetime.now(UTC).date()
        end_date = date_to or today
        start_date = date_from or (end_date - timedelta(days=29))
        if start_date > end_date:
            raise DomainValidationError("date_from must not be after date_to.")

        start = datetime.combine(start_date, time.min, tzinfo=UTC)
        end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC)
        return [
            DailySubmissionReport(day=day, claims=count, claimed_amount=amount)
            for day, count, amount in self.claims.submissions_by_day(
                submitted_from=start, submitted_to=end
            )
        ]
