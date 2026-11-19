"""Claim-to-reviewer assignment history."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.utils.time import utcnow

if TYPE_CHECKING:
    from app.models.claim import Claim
    from app.models.reviewer import Reviewer
    from app.models.user import User


class ClaimAssignment(Base):
    """One assignment interval.

    ``unassigned_at IS NULL`` marks the current assignment. A partial unique
    index guarantees at most one open assignment per claim.
    """

    __tablename__ = "claim_assignments"
    __table_args__ = (
        Index(
            "uq_claim_assignments_open_claim",
            "claim_id",
            unique=True,
            postgresql_where=text("unassigned_at IS NULL"),
        ),
        Index("ix_claim_assignments_reviewer_open", "reviewer_id", "unassigned_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    claim_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    reviewer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("reviewers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assigned_by_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    unassigned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    claim: Mapped[Claim] = relationship(back_populates="assignments")
    reviewer: Mapped[Reviewer] = relationship(back_populates="assignments")
    assigned_by: Mapped[User | None] = relationship(foreign_keys=[assigned_by_id])
