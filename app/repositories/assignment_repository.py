"""Claim assignment queries."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.claim_assignment import ClaimAssignment


class AssignmentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, assignment: ClaimAssignment) -> None:
        self.db.add(assignment)

    def get_open_for_claim(self, claim_id: int) -> ClaimAssignment | None:
        return self.db.scalar(
            select(ClaimAssignment).where(
                ClaimAssignment.claim_id == claim_id,
                ClaimAssignment.unassigned_at.is_(None),
            )
        )

    def list_for_claim(self, claim_id: int) -> list[ClaimAssignment]:
        statement = (
            select(ClaimAssignment)
            .where(ClaimAssignment.claim_id == claim_id)
            .order_by(ClaimAssignment.assigned_at.asc(), ClaimAssignment.id.asc())
        )
        return list(self.db.scalars(statement).all())
