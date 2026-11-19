"""Policy schemas."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import PolicyStatus, PolicyType
from app.schemas.common import ORMModel


class PolicyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int = Field(gt=0)
    policy_number: str = Field(min_length=3, max_length=64)
    policy_type: PolicyType
    coverage_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    start_date: date
    expiry_date: date
    status: PolicyStatus = PolicyStatus.ACTIVE

    @model_validator(mode="after")
    def validate_dates(self) -> "PolicyCreate":
        if self.expiry_date <= self.start_date:
            raise ValueError("Expiry date must be later than start date.")
        return self


class PolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_number: str | None = Field(default=None, min_length=3, max_length=64)
    policy_type: PolicyType | None = None
    coverage_amount: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )
    start_date: date | None = None
    expiry_date: date | None = None
    status: PolicyStatus | None = None

    @model_validator(mode="after")
    def require_change(self) -> "PolicyUpdate":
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


class PolicyRead(ORMModel):
    id: int
    customer_id: int
    policy_number: str
    policy_type: PolicyType
    coverage_amount: Decimal
    start_date: date
    expiry_date: date
    status: PolicyStatus
    created_at: datetime
    updated_at: datetime
