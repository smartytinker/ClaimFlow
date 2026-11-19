"""Audit log response schemas."""

from datetime import datetime
from typing import Any

from app.schemas.common import ORMModel


class AuditLogRead(ORMModel):
    id: int
    actor_id: int | None
    action: str
    entity_type: str
    entity_id: int
    old_values: dict[str, Any] | None
    new_values: dict[str, Any] | None
    reason: str | None
    created_at: datetime
