"""Claim request/response schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import ClaimStatus, ClaimType
from app.schemas.common import ORMModel


class ClaimCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Required for admins submitting on behalf of a customer; ignored for
    # customer accounts, which can only create their own claims.
    customer_id: int | None = Field(default=None, gt=0)
    policy_id: int = Field(gt=0)
    claim_type: ClaimType
    description: str = Field(min_length=10, max_length=5000)
    claimed_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    incident_date: date

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Description must contain at least 10 characters.")
        return value


class ClaimUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_type: ClaimType | None = None
    description: str | None = Field(default=None, min_length=10, max_length=5000)
    claimed_amount: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )
    incident_date: date | None = None

    @model_validator(mode="after")
    def require_change(self) -> "ClaimUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        null_fields = [
            field for field in self.model_fields_set if getattr(self, field) is None
        ]
        if null_fields:
            raise ValueError(
                f"Fields cannot be null: {', '.join(sorted(null_fields))}."
            )
        return self


class ClaimTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to_status: ClaimStatus
    reason: str | None = Field(default=None, max_length=2000)
    approved_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )


class ClaimAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer_id: int | None = Field(default=None, gt=0)
    reason: str | None = Field(default=None, max_length=1000)


class ClaimAssignmentRead(ORMModel):
    id: int
    claim_id: int
    reviewer_id: int
    assigned_by_id: int | None
    assigned_at: datetime
    unassigned_at: datetime | None
    reason: str | None


class ClaimRead(ORMModel):
    id: int
    customer_id: int
    policy_id: int
    claim_reference: str
    claim_type: ClaimType
    description: str
    claimed_amount: Decimal
    incident_date: date
    submitted_at: datetime
    status: ClaimStatus
    assigned_reviewer_id: int | None
    approved_amount: Decimal | None
    duplicate_flag: bool
    duplicate_risk_score: int | None
    duplicate_checked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ClaimHistoryRead(ORMModel):
    id: int
    from_status: ClaimStatus | None
    to_status: ClaimStatus
    changed_by_id: int | None
    changed_at: datetime
    reason: str | None


class DuplicateMatchRead(BaseModel):
    claim_id: int
    claim_reference: str
    risk_score: int
    matched_rules: list[str]
    status: ClaimStatus
    incident_date: date
    claimed_amount: Decimal


class DuplicateCheckRead(BaseModel):
    claim_id: int
    possible_duplicate: bool
    risk_score: int
    matches: list[DuplicateMatchRead]
    checked_at: datetime


ClaimSortBy = Literal[
    "created_at",
    "updated_at",
    "incident_date",
    "claimed_amount",
    "submitted_at",
    "claim_reference",
    "status",
]
