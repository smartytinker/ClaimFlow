"""Reviewer management endpoints."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.enums import ClaimStatus, ClaimType, UserRole
from app.models.reviewer import Reviewer
from app.models.user import User
from app.schemas.claim import ClaimRead
from app.schemas.common import Page
from app.schemas.reviewer import ReviewerCreate, ReviewerRead, ReviewerUpdate
from app.services.claim_service import ClaimService
from app.services.reviewer_service import ReviewerService

router = APIRouter(prefix="/reviewers", tags=["Reviewers"])


@router.post(
    "",
    response_model=ReviewerRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a reviewer account (admin only)",
)
def create_reviewer(
    payload: ReviewerCreate,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Reviewer:
    return ReviewerService(db).create_reviewer(actor=actor, payload=payload)


@router.get(
    "",
    response_model=Page[ReviewerRead],
    summary="List reviewers (admin and reviewers)",
)
def list_reviewers(
    active_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> Page[ReviewerRead]:
    reviewers, total = ReviewerService(db).list(
        active_only=active_only, limit=limit, offset=offset
    )
    return Page(
        items=[ReviewerRead.model_validate(reviewer) for reviewer in reviewers],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{reviewer_id}",
    response_model=ReviewerRead,
    summary="Get a reviewer",
)
def get_reviewer(
    reviewer_id: int,
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> Reviewer:
    return ReviewerService(db).get(reviewer_id)


@router.patch(
    "/{reviewer_id}",
    response_model=ReviewerRead,
    summary="Update reviewer specialization or active flag (admin only)",
)
def update_reviewer(
    reviewer_id: int,
    payload: ReviewerUpdate,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Reviewer:
    return ReviewerService(db).update(
        actor=actor, reviewer_id=reviewer_id, payload=payload
    )


@router.get(
    "/{reviewer_id}/claims",
    response_model=Page[ClaimRead],
    summary="Claims currently assigned to a reviewer",
)
def list_reviewer_claims(
    reviewer_id: int,
    status_filter: ClaimStatus | None = Query(default=None, alias="status"),
    claim_type: ClaimType | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> Page[ClaimRead]:
    claims, total = ClaimService(db).list_for_reviewer(
        actor=actor,
        reviewer_id=reviewer_id,
        status=status_filter,
        claim_type=claim_type,
        limit=limit,
        offset=offset,
    )
    return Page(
        items=[ClaimRead.model_validate(claim) for claim in claims],
        total=total,
        limit=limit,
        offset=offset,
    )
