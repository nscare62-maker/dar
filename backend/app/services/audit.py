"""Audit log persistence helper."""

import uuid
from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog


async def write_audit_log(
    db: AsyncSession,
    *,
    actor_id: Optional[uuid.UUID],
    actor_email: str,
    actor_role: str,
    action: str,
    entity_type: str,
    entity_id: str = "",
    details: Optional[Dict[str, Any]] = None,
    ip_address: str = "",
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor_id,
        actor_email=actor_email,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    return entry
