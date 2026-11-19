"""Reporting response schemas."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.models.enums import ClaimStatus, ClaimType


class OverviewReport(BaseModel):
    total_claims: int
    total_claimed_amount: Decimal
    total_approved_amount: Decimal
    pending_claims: int
    date_from: date | None
    date_to: date | None


class StatusBreakdown(BaseModel):
    status: ClaimStatus
    claims: int
    claimed_amount: Decimal


class TypeBreakdown(BaseModel):
    claim_type: ClaimType
    claims: int
    claimed_amount: Decimal


class ReviewerWorkloadReport(BaseModel):
    reviewer_id: int
    full_name: str
    email: str
    is_active: bool
    active_claims: int


class DailySubmissionReport(BaseModel):
    day: date
    claims: int
    claimed_amount: Decimal
