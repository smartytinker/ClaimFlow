"""Read-only audit log endpoints (admin only)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.enums import UserRole
from app.schemas.audit import AuditLogRead
from app.schemas.common import Page
from app.services.audit_service import AuditService

router = APIRouter(
    prefix="/audit-logs",
    tags=["Audit"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)


@router.get("", response_model=Page[AuditLogRead], summary="List audit records")
def list_audit_logs(
    entity_type: str | None = Query(default=None, max_length=32),
    entity_id: int | None = Query(default=None, gt=0),
    actor_id: int | None = Query(default=None, gt=0),
    action: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> Page[AuditLogRead]:
    logs, total = AuditService(db).list(
        entity_type=entity_type,
        entity_id=entity_id,
        actor_id=actor_id,
        action=action,
        limit=limit,
        offset=offset,
    )
    return Page(
        items=[AuditLogRead.model_validate(log) for log in logs],
        total=total,
        limit=limit,
        offset=offset,
    )
