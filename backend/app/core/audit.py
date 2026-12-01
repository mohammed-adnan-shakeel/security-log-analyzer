"""Audit log helper.

Writes a row and commits. Callers must ensure the primary operation has
already been committed — audit's commit otherwise flushes partial state.
"""
from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.http import client_ip
from app.core.logging import get_logger
from app.models.audit_log import AuditLog

logger = get_logger(__name__)


async def write_audit(
    db: AsyncSession,
    *,
    action: str,
    request: Request | None = None,
    user_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    resource_type: str | None = None,
    resource_id: uuid.UUID | None = None,
    metadata: dict | None = None,
) -> None:
    """Record a security-relevant action. Never raises.

    Audit write failure is logged at ERROR level. The originating
    operation has already succeeded — losing the audit row is preferable
    to surfacing a false failure to the caller.
    """
    try:
        db.add(
            AuditLog(
                action=action,
                user_id=user_id,
                organization_id=organization_id,
                resource_type=resource_type,
                resource_id=resource_id,
                ip_address=client_ip(request) if request else None,
                user_agent=(
                    (request.headers.get("user-agent") or "")[:512] or None
                )
                if request
                else None,
                audit_metadata=metadata or {},
            )
        )
        await db.commit()
    except Exception:  # noqa: BLE001 — audit must never break the caller
        logger.exception(
            "audit_write_failed",
            extra={"action": action, "resource_id": str(resource_id) if resource_id else None},
        )
        await db.rollback()