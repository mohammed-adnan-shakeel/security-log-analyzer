"""Persistence layer for SecurityEvent rows.

Dedup strategy: rely on the DB unique constraint ``uq_events_org_uid``
and use Postgres ``ON CONFLICT DO NOTHING``. A bulk insert returns the
count of rows actually inserted, so we know accepted vs duplicate.
"""
import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.security_event import SecurityEvent
from app.schemas.event import NormalizedEvent


async def insert_events(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    ingestion_batch_id: uuid.UUID,
    events: list[NormalizedEvent],
    raw_by_uid: dict[str, str],
) -> int:
    """Bulk-insert events, silently ignoring duplicate ``event_uid`` rows.

    Returns the number of rows actually inserted.
    """
    if not events:
        return 0

    values = [
        {
            "id": uuid.uuid4(),
            "organization_id": organization_id,
            "ingestion_batch_id": ingestion_batch_id,
            "source_id": None,  # Phase 4 will populate for collector-ingested
            "event_uid": ev.event_uid,
            "event_timestamp": ev.timestamp,
            "received_at": datetime.utcnow(),
            "event_type": ev.event_type.value,
            "source_ip": ev.source_ip,
            "destination_ip": ev.destination_ip,
            "username": ev.username,
            "hostname": ev.hostname,
            "service": ev.service,
            "severity": ev.severity.value,
            "message": ev.message,
            "raw_event": raw_by_uid.get(ev.event_uid),
            "normalized_data": {
                "attributes": ev.attributes,
                "severity": ev.severity.value,
                "event_type": ev.event_type.value,
            },
        }
        for ev in events
    ]

    dialect = db.bind.dialect.name if db.bind is not None else "postgresql"
    insert_fn = sqlite_insert if dialect == "sqlite" else pg_insert

    stmt = insert_fn(SecurityEvent).values(values).on_conflict_do_nothing(
        index_elements=["organization_id", "event_uid"]
    )
    result = await db.execute(stmt)
    await db.commit()

    # SQLAlchemy reports rowcount as -1 for some drivers on bulk inserts.
    # Fall back to a bounded re-query to count what we actually own.
    if result.rowcount is not None and result.rowcount >= 0:
        return result.rowcount

    uids = [ev.event_uid for ev in events]
    count = await db.scalar(
        select(func.count())
        .select_from(SecurityEvent)
        .where(
            SecurityEvent.organization_id == organization_id,
            SecurityEvent.event_uid.in_(uids),
        )
    )
    return int(count or 0)


async def list_events(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
    event_type: str | None = None,
    source_ip: str | None = None,
    username: str | None = None,
    severity: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> tuple[list[SecurityEvent], int]:
    base_filters = [SecurityEvent.organization_id == organization_id]
    if event_type:
        base_filters.append(SecurityEvent.event_type == event_type)
    if source_ip:
        base_filters.append(SecurityEvent.source_ip == source_ip)
    if username:
        base_filters.append(SecurityEvent.username == username)
    if severity:
        base_filters.append(SecurityEvent.severity == severity)
    if since:
        base_filters.append(SecurityEvent.event_timestamp >= since)
    if until:
        base_filters.append(SecurityEvent.event_timestamp <= until)

    total = await db.scalar(
        select(func.count()).select_from(SecurityEvent).where(*base_filters)
    )
    rows = await db.scalars(
        select(SecurityEvent)
        .where(*base_filters)
        .order_by(SecurityEvent.event_timestamp.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(rows.all()), int(total or 0)