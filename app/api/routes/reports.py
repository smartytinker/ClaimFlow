"""Reporting endpoints (admin and reviewers)."""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.report import (
    DailySubmissionReport,
    OverviewReport,
    ReviewerWorkloadReport,
    StatusBreakdown,
    TypeBreakdown,
)
from app.services.report_service import ReportService

router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER))],
)


@router.get("/overview", response_model=OverviewReport, summary="Claim totals")
def overview(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
) -> OverviewReport:
    return ReportService(db).overview(date_from=date_from, date_to=date_to)


@router.get(
    "/claims-by-status",
    response_model=list[StatusBreakdown],
    summary="Claim counts and amounts grouped by status",
)
def claims_by_status(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
) -> list[StatusBreakdown]:
    return ReportService(db).claims_by_status(date_from=date_from, date_to=date_to)


@router.get(
    "/claims-by-type",
    response_model=list[TypeBreakdown],
    summary="Claim counts and amounts grouped by type",
)
def claims_by_type(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
) -> list[TypeBreakdown]:
    return ReportService(db).claims_by_type(date_from=date_from, date_to=date_to)


@router.get(
    "/reviewer-workload",
    response_model=list[ReviewerWorkloadReport],
    summary="Active claim load per reviewer",
)
def reviewer_workload(
    db: Session = Depends(get_db),
) -> list[ReviewerWorkloadReport]:
    return ReportService(db).reviewer_workload()


@router.get(
    "/submissions",
    response_model=list[DailySubmissionReport],
    summary="Daily claim submissions (defaults to the last 30 days)",
)
def submissions(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
) -> list[DailySubmissionReport]:
    return ReportService(db).submissions_by_day(date_from=date_from, date_to=date_to)
