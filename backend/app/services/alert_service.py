import uuid
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.alert import Alert
from app.models.alert_event import AlertEvent
from app.models.security_event import SecurityEvent


async def list_alerts(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
    alert_status: str | None = None,
    severity: str | None = None,
    rule_code: str | None = None,
    source_ip: str | None = None,
    username: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> tuple[list[Alert], int]:
    filters = [Alert.organization_id == organization_id]
    if alert_status:
        filters.append(Alert.status == alert_status)
    if severity:
        filters.append(Alert.severity == severity)
    if rule_code:
        filters.append(Alert.rule_code == rule_code)
    if source_ip:
        filters.append(Alert.source_ip == source_ip)
    if username:
        filters.append(Alert.username == username)
    if since:
        filters.append(Alert.created_at >= since)
    if until:
        filters.append(Alert.created_at <= until)

    total = await db.scalar(
        select(func.count()).select_from(Alert).where(*filters)
    )
    rows = await db.scalars(
        select(Alert)
        .where(*filters)
        .order_by(Alert.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(rows.all()), int(total or 0)


async def get_alert(
    db: AsyncSession, *, organization_id: uuid.UUID, alert_id: uuid.UUID
) -> Alert:
    alert = await db.scalar(
        select(Alert).where(
            Alert.id == alert_id,
            Alert.organization_id == organization_id,
        )
    )
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        )
    return alert


async def update_status(
    db: AsyncSession, alert: Alert, new_status: str
) -> Alert:
    alert.status = new_status
    await db.commit()
    await db.refresh(alert)
    return alert


async def get_timeline(
    db: AsyncSession, alert: Alert
) -> list[tuple[SecurityEvent, datetime]]:
    """Return ``(event, linked_at)`` pairs ordered by event_timestamp."""
    rows = await db.execute(
        select(SecurityEvent, AlertEvent.created_at)
        .join(AlertEvent, AlertEvent.event_id == SecurityEvent.id)
        .where(AlertEvent.alert_id == alert.id)
        .order_by(SecurityEvent.event_timestamp)
    )
    return [(ev, linked_at) for ev, linked_at in rows.all()]