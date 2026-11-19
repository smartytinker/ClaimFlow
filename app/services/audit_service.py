"""Audit log creation and querying.

Audit records are append-only. This service is the only place that constructs
them, which keeps the action vocabulary consistent.
"""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.enums import AuditAction
from app.repositories.audit_repository import AuditRepository


def _serialize(value: Any) -> Any:
    """Convert common domain types into JSON-safe audit values."""
    if isinstance(value, dict):
        return {str(key): _serialize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_serialize(item) for item in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    return value


class AuditService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = AuditRepository(db)

    def record(
        self,
        *,
        actor_id: int | None,
        action: AuditAction | str,
        entity_type: str,
        entity_id: int,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
        reason: str | None = None,
    ) -> AuditLog:
        log = AuditLog(
            actor_id=actor_id,
            action=str(action),
            entity_type=entity_type,
            entity_id=entity_id,
            old_values=_serialize(old_values) if old_values is not None else None,
            new_values=_serialize(new_values) if new_values is not None else None,
            reason=reason,
        )
        self.repository.add(log)
        return log

    def list(
        self,
        *,
        entity_type: str | None = None,
        entity_id: int | None = None,
        actor_id: int | None = None,
        action: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[AuditLog], int]:
        return self.repository.list(
            entity_type=entity_type,
            entity_id=entity_id,
            actor_id=actor_id,
            action=action,
            limit=limit,
            offset=offset,
        )
