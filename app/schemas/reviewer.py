"""Reviewer schemas."""

from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.common import ORMModel


class ReviewerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    specialization: str | None = Field(default=None, max_length=100)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Full name must not be blank.")
        return value


class ReviewerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    specialization: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "ReviewerUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        if "is_active" in self.model_fields_set and self.is_active is None:
            raise ValueError("is_active cannot be null.")
        return self


class ReviewerRead(ORMModel):
    id: int
    user_id: int
    full_name: str
    email: str
    specialization: str | None
    is_active: bool
    created_at: datetime


class ReviewerWorkloadRead(BaseModel):
    reviewer_id: int
    full_name: str
    email: str
    is_active: bool
    active_claims: int
