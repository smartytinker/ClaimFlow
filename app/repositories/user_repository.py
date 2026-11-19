"""User queries."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import UserRole
from app.models.user import User


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email.lower()))

    def add(self, user: User) -> None:
        self.db.add(user)

    def count_active_admins(self, *, exclude_user_id: int | None = None) -> int:
        conditions = [
            User.role == UserRole.ADMIN,
            User.is_active.is_(True),
        ]
        if exclude_user_id is not None:
            conditions.append(User.id != exclude_user_id)
        return self.db.scalar(select(func.count(User.id)).where(*conditions)) or 0

    def list(
        self,
        *,
        role: UserRole | None = None,
        is_active: bool | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[User], int]:
        conditions = []
        if role is not None:
            conditions.append(User.role == role)
        if is_active is not None:
            conditions.append(User.is_active == is_active)

        total = self.db.scalar(select(func.count(User.id)).where(*conditions)) or 0
        statement = (
            select(User)
            .where(*conditions)
            .order_by(User.created_at.desc(), User.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(statement).all()), total
