"""Source lifecycle: create, rotate credentials, heartbeat, status."""
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.collector_keys import generate_collector_key, hash_collector_key
from app.models.collector_credential import CollectorCredential
from app.models.monitoring_source import MonitoringSource

# A source is considered offline if its last heartbeat is older than
# ONLINE_THRESHOLD. With a 60s heartbeat interval, this allows 2 misses
# before the dashboard flips a source to offline.
ONLINE_THRESHOLD_SECONDS = 180


def compute_status(source: MonitoringSource, now: datetime | None = None) -> str:
    if source.last_heartbeat is None:
        return "never_connected"

    now = now or datetime.now(timezone.utc)
    last_heartbeat = source.last_heartbeat

    # SQLite may return UTC timestamps without timezone information.
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    else:
        now = now.astimezone(timezone.utc)

    if last_heartbeat.tzinfo is None:
        last_heartbeat = last_heartbeat.replace(tzinfo=timezone.utc)
    else:
        last_heartbeat = last_heartbeat.astimezone(timezone.utc)

    age = (now - last_heartbeat).total_seconds()
    return "online" if age < ONLINE_THRESHOLD_SECONDS else "offline"


async def create_source(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    name: str,
    hostname: str | None,
    platform: str | None,
) -> tuple[MonitoringSource, CollectorCredential, str]:
    """Create source + initial credential. Returns ``(source, credential, raw_key)``.

    The raw key is returned to the caller exactly once and must be shown
    to the operator immediately. It is not recoverable.
    """
    existing = await db.scalar(
        select(MonitoringSource).where(
            MonitoringSource.organization_id == organization_id,
            MonitoringSource.name == name,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A source with this name already exists",
        )

    source = MonitoringSource(
        organization_id=organization_id,
        name=name,
        hostname=hostname,
        platform=platform,
    )
    db.add(source)
    await db.flush()

    credential, raw_key = await _mint_credential(db, source.id)
    await db.commit()
    await db.refresh(source)
    return source, credential, raw_key


async def rotate_credential(
    db: AsyncSession, source: MonitoringSource
) -> tuple[CollectorCredential, str]:
    """Issue a new credential and revoke all existing active ones atomically."""
    now = datetime.now(timezone.utc)
    active = await db.scalars(
        select(CollectorCredential).where(
            CollectorCredential.source_id == source.id,
            CollectorCredential.revoked_at.is_(None),
        )
    )
    for cred in active.all():
        cred.revoked_at = now

    credential, raw_key = await _mint_credential(db, source.id)
    await db.commit()
    await db.refresh(credential)
    return credential, raw_key


async def revoke_credential(
    db: AsyncSession, source_id: uuid.UUID, credential_id: uuid.UUID
) -> None:
    cred = await db.scalar(
        select(CollectorCredential).where(
            CollectorCredential.id == credential_id,
            CollectorCredential.source_id == source_id,
        )
    )
    if cred is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        )
    if cred.revoked_at is None:
        cred.revoked_at = datetime.now(timezone.utc)
        await db.commit()


async def list_credentials(
    db: AsyncSession, source_id: uuid.UUID
) -> list[CollectorCredential]:
    rows = await db.scalars(
        select(CollectorCredential)
        .where(CollectorCredential.source_id == source_id)
        .order_by(CollectorCredential.created_at.desc())
    )
    return list(rows.all())


async def list_sources(
    db: AsyncSession, organization_id: uuid.UUID
) -> list[MonitoringSource]:
    rows = await db.scalars(
        select(MonitoringSource)
        .where(MonitoringSource.organization_id == organization_id)
        .order_by(MonitoringSource.created_at)
    )
    return list(rows.all())


async def get_source(
    db: AsyncSession, organization_id: uuid.UUID, source_id: uuid.UUID
) -> MonitoringSource:
    source = await db.scalar(
        select(MonitoringSource).where(
            MonitoringSource.id == source_id,
            MonitoringSource.organization_id == organization_id,
        )
    )
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        )
    return source


async def delete_source(
    db: AsyncSession, organization_id: uuid.UUID, source_id: uuid.UUID
) -> None:
    source = await get_source(db, organization_id, source_id)
    await db.delete(source)
    await db.commit()


async def record_heartbeat(
    db: AsyncSession, source: MonitoringSource, agent_version: str | None
) -> datetime:
    now = datetime.now(timezone.utc)
    source.last_heartbeat = now
    if agent_version:
        source.agent_version = agent_version[:32]
    await db.commit()
    return now


async def authenticate_collector(
    db: AsyncSession, raw_key: str
) -> MonitoringSource:
    """Look up source by hashed API key. Raises 401 for any failure mode."""
    key_hash = hash_collector_key(raw_key)
    cred = await db.scalar(
        select(CollectorCredential).where(
            CollectorCredential.key_hash == key_hash,
            CollectorCredential.revoked_at.is_(None),
        )
    )
    if cred is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid collector key",
            headers={"WWW-Authenticate": "Collector"},
        )
    source = await db.get(MonitoringSource, cred.source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid collector key",
            headers={"WWW-Authenticate": "Collector"},
        )
    return source


async def _mint_credential(
    db: AsyncSession, source_id: uuid.UUID
) -> tuple[CollectorCredential, str]:
    raw_key, key_hash, key_prefix = generate_collector_key()
    credential = CollectorCredential(
        source_id=source_id,
        key_hash=key_hash,
        key_prefix=key_prefix,
    )
    db.add(credential)
    await db.flush()
    return credential, raw_key