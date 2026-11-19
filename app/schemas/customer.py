"""Customer schemas."""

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


class CustomerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Full name must not be blank.")
        return value


class CustomerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)

    @model_validator(mode="after")
    def require_change(self) -> "CustomerUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        if "email" in self.model_fields_set and self.email is None:
            raise ValueError("Email cannot be null.")
        if "full_name" in self.model_fields_set and self.full_name is None:
            raise ValueError("Full name cannot be null.")
        return self


class CustomerRead(ORMModel):
    id: int
    user_id: int | None
    full_name: str
    email: str
    phone: str | None
    created_at: datetime
    updated_at: datetime
