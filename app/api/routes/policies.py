"""Policy endpoints."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.enums import PolicyStatus, PolicyType, UserRole
from app.models.policy import Policy
from app.models.user import User
from app.schemas.common import Page
from app.schemas.policy import PolicyCreate, PolicyRead, PolicyUpdate
from app.services.policy_service import PolicyService

router = APIRouter(prefix="/policies", tags=["Policies"])


@router.post(
    "",
    response_model=PolicyRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a policy (admin only)",
)
def create_policy(
    payload: PolicyCreate,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Policy:
    return PolicyService(db).create(actor=actor, payload=payload)


@router.get("", response_model=Page[PolicyRead], summary="List policies")
def list_policies(
    customer_id: int | None = Query(default=None, gt=0),
    status_filter: PolicyStatus | None = Query(default=None, alias="status"),
    policy_type: PolicyType | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[PolicyRead]:
    policies, total = PolicyService(db).list_for_actor(
        actor=actor,
        customer_id=customer_id,
        status=status_filter,
        policy_type=policy_type,
        limit=limit,
        offset=offset,
    )
    return Page(
        items=[PolicyRead.model_validate(policy) for policy in policies],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{policy_id}", response_model=PolicyRead, summary="Get a policy")
def get_policy(
    policy_id: int,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Policy:
    return PolicyService(db).get_for_actor(policy_id, actor)


@router.patch(
    "/{policy_id}",
    response_model=PolicyRead,
    summary="Update a policy (admin only)",
)
def update_policy(
    policy_id: int,
    payload: PolicyUpdate,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Policy:
    return PolicyService(db).update(actor=actor, policy_id=policy_id, payload=payload)
