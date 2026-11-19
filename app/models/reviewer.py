"""Reviewer profile linked to a user account."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, ForeignKey, Identity, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.claim import Claim
    from app.models.claim_assignment import ClaimAssignment
    from app.models.user import User


class Reviewer(TimestampMixin, Base):
    __tablename__ = "reviewers"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    specialization: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    user: Mapped[User] = relationship(back_populates="reviewer")
    assigned_claims: Mapped[list[Claim]] = relationship(
        back_populates="assigned_reviewer"
    )
    assignments: Mapped[list[ClaimAssignment]] = relationship(back_populates="reviewer")

    def __repr__(self) -> str:
        return f"<Reviewer id={self.id} user_id={self.user_id}>"

    @property
    def full_name(self) -> str:
        return self.user.full_name

    @property
    def email(self) -> str:
        return self.user.email
