"""Admin user-management endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.auth import UserRead, UserStatusUpdate
from app.schemas.common import Page
from app.services.auth_service import AuthService

router = APIRouter(
    prefix="/users",
    tags=["Users"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)


@router.get("", response_model=Page[UserRead], summary="List user accounts")
def list_users(
    role: UserRole | None = None,
    is_active: bool | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> Page[UserRead]:
    users, total = AuthService(db).list_users(
        role=role, is_active=is_active, limit=limit, offset=offset
    )
    return Page(
        items=[UserRead.model_validate(user) for user in users],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/{user_id}/status",
    response_model=UserRead,
    summary="Activate or deactivate a user account",
)
def set_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> User:
    return AuthService(db).set_user_active(
        actor=actor, user_id=user_id, is_active=payload.is_active
    )
