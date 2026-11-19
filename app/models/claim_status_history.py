"""Append-only claim status history."""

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ClaimStatus, enum_type
from app.utils.time import utcnow

if TYPE_CHECKING:
    from app.models.claim import Claim
    from app.models.user import User


class ClaimStatusHistory(Base):
    __tablename__ = "claim_status_history"
    __table_args__ = (
        Index("ix_claim_status_history_claim_changed", "claim_id", "changed_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    claim_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    from_status: Mapped[ClaimStatus | None] = mapped_column(
        enum_type(ClaimStatus, "claim_status_from"), nullable=True
    )
    to_status: Mapped[ClaimStatus] = mapped_column(
        enum_type(ClaimStatus, "claim_status_to"), nullable=False
    )
    changed_by_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    claim: Mapped[Claim] = relationship(back_populates="status_history")
    changed_by: Mapped[User | None] = relationship(foreign_keys=[changed_by_id])
