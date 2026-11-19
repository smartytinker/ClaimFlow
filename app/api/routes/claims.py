"""Claim endpoints, including workflow and assignment actions."""

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.claim import Claim
from app.models.enums import ClaimStatus, ClaimType, UserRole
from app.models.user import User
from app.schemas.claim import (
    ClaimAssignmentRead,
    ClaimAssignRequest,
    ClaimCreate,
    ClaimHistoryRead,
    ClaimRead,
    ClaimSortBy,
    ClaimTransitionRequest,
    ClaimUpdate,
    DuplicateCheckRead,
    DuplicateMatchRead,
)
from app.schemas.common import Page
from app.services.assignment_service import AssignmentService
from app.services.claim_service import ClaimService
from app.services.duplicate_detection import DuplicateResult
from app.services.workflow_service import WorkflowService

router = APIRouter(prefix="/claims", tags=["Claims"])


def _duplicate_response(claim_id: int, result: DuplicateResult) -> DuplicateCheckRead:
    return DuplicateCheckRead(
        claim_id=claim_id,
        possible_duplicate=result.possible_duplicate,
        risk_score=result.risk_score,
        matches=[
            DuplicateMatchRead(
                claim_id=match.claim_id,
                claim_reference=match.claim_reference,
                risk_score=match.risk_score,
                matched_rules=list(match.matched_rules),
                status=match.status,
                incident_date=match.incident_date,
                claimed_amount=match.claimed_amount,
            )
            for match in result.matches
        ],
        checked_at=result.checked_at,
    )


@router.post(
    "",
    response_model=ClaimRead,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a claim (customer, or admin on behalf of a customer)",
)
def create_claim(
    payload: ClaimCreate,
    actor: User = Depends(require_roles(UserRole.CUSTOMER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Claim:
    return ClaimService(db).create(actor=actor, payload=payload)


@router.get(
    "",
    response_model=Page[ClaimRead],
    summary="List claims (scoped by role)",
)
def list_claims(
    customer_id: int | None = Query(default=None, gt=0),
    reviewer_id: int | None = Query(default=None, gt=0),
    status_filter: ClaimStatus | None = Query(default=None, alias="status"),
    claim_type: ClaimType | None = None,
    policy_id: int | None = Query(default=None, gt=0),
    incident_from: date | None = None,
    incident_to: date | None = None,
    submitted_from: date | None = None,
    submitted_to: date | None = None,
    sort_by: ClaimSortBy = "created_at",
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[ClaimRead]:
    claims, total = ClaimService(db).list_for_actor(
        actor=actor,
        customer_id=customer_id,
        reviewer_id=reviewer_id,
        status=status_filter,
        claim_type=claim_type,
        policy_id=policy_id,
        incident_from=incident_from,
        incident_to=incident_to,
        submitted_from=submitted_from,
        submitted_to=submitted_to,
        sort_by=sort_by,
        descending=sort_order == "desc",
        limit=limit,
        offset=offset,
    )
    return Page(
        items=[ClaimRead.model_validate(claim) for claim in claims],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{claim_id}", response_model=ClaimRead, summary="Get a claim")
def get_claim(
    claim_id: int,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Claim:
    return ClaimService(db).get_for_actor(claim_id, actor)


@router.patch(
    "/{claim_id}",
    response_model=ClaimRead,
    summary="Update claim details where permitted",
)
def update_claim(
    claim_id: int,
    payload: ClaimUpdate,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Claim:
    return ClaimService(db).update(claim_id=claim_id, actor=actor, payload=payload)


@router.post(
    "/{claim_id}/assign",
    response_model=ClaimRead,
    summary="Assign or reassign a claim (admin only; auto-assign if omitted)",
)
def assign_claim(
    claim_id: int,
    payload: ClaimAssignRequest,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Claim:
    return AssignmentService(db).assign(
        actor=actor,
        claim_id=claim_id,
        reviewer_id=payload.reviewer_id,
        reason=payload.reason,
    )


@router.post(
    "/{claim_id}/transition",
    response_model=ClaimRead,
    summary="Move a claim through the workflow",
)
def transition_claim(
    claim_id: int,
    payload: ClaimTransitionRequest,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Claim:
    return WorkflowService(db).transition(
        claim_id=claim_id, actor=actor, payload=payload
    )


@router.get(
    "/{claim_id}/history",
    response_model=list[ClaimHistoryRead],
    summary="Status history for a claim",
)
def claim_history(
    claim_id: int,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ClaimService(db).history_for_actor(claim_id, actor)


@router.get(
    "/{claim_id}/duplicates",
    response_model=DuplicateCheckRead,
    summary="Explainable duplicate-claim check",
)
def claim_duplicates(
    claim_id: int,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DuplicateCheckRead:
    result = ClaimService(db).duplicates_for_actor(claim_id, actor)
    return _duplicate_response(claim_id, result)


@router.get(
    "/{claim_id}/assignments",
    response_model=list[ClaimAssignmentRead],
    summary="Assignment history (admin only)",
)
def claim_assignments(
    claim_id: int,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return AssignmentService(db).history_for_actor(claim_id, actor)
