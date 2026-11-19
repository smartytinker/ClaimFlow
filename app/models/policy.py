"""Policy model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import PolicyStatus, PolicyType, enum_type
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.claim import Claim
    from app.models.customer import Customer


class Policy(TimestampMixin, Base):
    __tablename__ = "policies"
    __table_args__ = (
        CheckConstraint("coverage_amount > 0", name="coverage_amount_positive"),
        CheckConstraint("expiry_date > start_date", name="dates_ordered"),
        Index("ix_policies_customer_id", "customer_id"),
        Index("ix_policies_status", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    policy_type: Mapped[PolicyType] = mapped_column(
        enum_type(PolicyType, "policy_type"), nullable=False
    )
    coverage_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[PolicyStatus] = mapped_column(
        enum_type(PolicyStatus, "policy_status"),
        nullable=False,
        default=PolicyStatus.ACTIVE,
    )

    customer: Mapped[Customer] = relationship(back_populates="policies")
    claims: Mapped[list[Claim]] = relationship(back_populates="policy")

    def __repr__(self) -> str:
        return f"<Policy id={self.id} number={self.policy_number!r}>"
