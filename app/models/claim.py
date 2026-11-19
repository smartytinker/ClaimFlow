"""Insurance claim model."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ClaimStatus, ClaimType, enum_type
from app.models.mixins import TimestampMixin
from app.utils.time import utcnow

if TYPE_CHECKING:
    from app.models.claim_assignment import ClaimAssignment
    from app.models.claim_status_history import ClaimStatusHistory
    from app.models.customer import Customer
    from app.models.policy import Policy
    from app.models.reviewer import Reviewer


class Claim(TimestampMixin, Base):
    __tablename__ = "claims"
    __table_args__ = (
        CheckConstraint("claimed_amount > 0", name="claimed_amount_positive"),
        CheckConstraint(
            "approved_amount IS NULL OR approved_amount >= 0",
            name="approved_amount_non_negative",
        ),
        CheckConstraint(
            (
                "duplicate_risk_score IS NULL OR "
                "(duplicate_risk_score >= 0 AND duplicate_risk_score <= 100)"
            ),
            name="duplicate_risk_score_range",
        ),
        Index("ix_claims_status", "status"),
        Index("ix_claims_customer_id", "customer_id"),
        Index("ix_claims_policy_id", "policy_id"),
        Index("ix_claims_incident_date", "incident_date"),
        Index("ix_claims_assigned_reviewer_id", "assigned_reviewer_id"),
        Index("ix_claims_status_created_at", "status", "created_at"),
        Index("ix_claims_claim_type", "claim_type"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    policy_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("policies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    claim_reference: Mapped[str] = mapped_column(
        String(40), unique=True, nullable=False
    )
    claim_type: Mapped[ClaimType] = mapped_column(
        enum_type(ClaimType, "claim_type"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    claimed_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    incident_date: Mapped[date] = mapped_column(Date, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )
    status: Mapped[ClaimStatus] = mapped_column(
        enum_type(ClaimStatus, "claim_status"),
        nullable=False,
        default=ClaimStatus.SUBMITTED,
    )
    assigned_reviewer_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("reviewers.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    duplicate_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    duplicate_risk_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duplicate_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    customer: Mapped[Customer] = relationship(back_populates="claims")
    policy: Mapped[Policy] = relationship(back_populates="claims")
    assigned_reviewer: Mapped[Reviewer | None] = relationship(
        back_populates="assigned_claims"
    )
    assignments: Mapped[list[ClaimAssignment]] = relationship(
        back_populates="claim",
        cascade="all, delete-orphan",
        order_by="ClaimAssignment.assigned_at",
    )
    status_history: Mapped[list[ClaimStatusHistory]] = relationship(
        back_populates="claim",
        cascade="all, delete-orphan",
        order_by="ClaimStatusHistory.changed_at",
    )

    def __repr__(self) -> str:
        return (
            f"<Claim id={self.id} reference={self.claim_reference!r} "
            f"status={self.status}>"
        )
