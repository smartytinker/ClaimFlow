"""Reviewer profile management and workload."""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.security import hash_password
from app.models.enums import AuditAction, UserRole
from app.models.reviewer import Reviewer
from app.models.user import User
from app.repositories.reviewer_repository import ReviewerRepository
from app.repositories.user_repository import UserRepository
from app.schemas.reviewer import ReviewerCreate, ReviewerUpdate
from app.services.audit_service import AuditService


class ReviewerService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.reviewers = ReviewerRepository(db)
        self.users = UserRepository(db)
        self.audit = AuditService(db)

    def create_reviewer(self, *, actor: User, payload: ReviewerCreate) -> Reviewer:
        email = str(payload.email).lower()
        if self.users.get_by_email(email):
            raise ConflictError("A user with this email already exists.")

        user = User(
            email=email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            role=UserRole.REVIEWER,
        )
        self.users.add(user)
        try:
            self.db.flush()
            reviewer = Reviewer(
                user_id=user.id,
                specialization=payload.specialization,
            )
            self.reviewers.add(reviewer)
            self.db.flush()

            self.audit.record(
                actor_id=actor.id,
                action=AuditAction.REVIEWER_CREATED,
                entity_type="REVIEWER",
                entity_id=reviewer.id,
                new_values={
                    "user_id": user.id,
                    "email": email,
                    "specialization": payload.specialization,
                },
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "Could not create reviewer; email may be in use."
            ) from exc

        return self.get(reviewer.id)

    def get(self, reviewer_id: int) -> Reviewer:
        reviewer = self.reviewers.get(reviewer_id)
        if reviewer is None:
            raise NotFoundError("Reviewer not found.")
        return reviewer

    def get_for_user(self, user: User) -> Reviewer:
        reviewer = self.reviewers.get_by_user_id(user.id)
        if reviewer is None:
            raise ForbiddenError("No reviewer profile is associated with this account.")
        return reviewer

    def list(
        self, *, active_only: bool, limit: int, offset: int
    ) -> tuple[list[Reviewer], int]:
        return self.reviewers.list(active_only=active_only, limit=limit, offset=offset)

    def update(
        self, *, actor: User, reviewer_id: int, payload: ReviewerUpdate
    ) -> Reviewer:
        reviewer = self.get(reviewer_id)
        changes = payload.model_dump(exclude_unset=True)
        if not changes:
            return reviewer

        old_values = {key: getattr(reviewer, key) for key in changes}
        for key, value in changes.items():
            setattr(reviewer, key, value)

        self.audit.record(
            actor_id=actor.id,
            action=AuditAction.REVIEWER_UPDATED,
            entity_type="REVIEWER",
            entity_id=reviewer.id,
            old_values=old_values,
            new_values=changes,
        )
        self.db.commit()
        self.db.refresh(reviewer)
        return reviewer

    def workload(
        self, *, active_only: bool = False
    ) -> list[tuple[Reviewer, str, str, int]]:
        return self.reviewers.workload(active_only=active_only)
