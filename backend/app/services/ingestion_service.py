"""High-level upload orchestration.

Flow:
  validate upload → hash file → parse → normalize → persist batch row
  → bulk-insert events (dedup) → update batch counters → return summary

All processing is synchronous within the request. With the 10 MB file
and 100k event limits in ``UploadLimits``, worst-case wall time is a
few seconds — acceptable for a historical-upload API.
"""
import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.ingestion_batch import IngestionBatch
from app.parsers import parse_file
from app.parsers.base import ParseError
from app.services import event_service, normalization_service
from app.models.monitoring_source import MonitoringSource
from app.parsers.linux_auth import LinuxAuthParser

logger = get_logger(__name__)


@dataclass(frozen=True)
class UploadLimits:
    max_bytes: int = 10 * 1024 * 1024          # 10 MB
    max_lines: int = 100_000


async def process_upload(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    created_by_user_id: uuid.UUID,
    filename: str,
    content: bytes,
    fmt: str = "auto",
    source_hostname: str | None = None,
    limits: UploadLimits = UploadLimits(),
) -> tuple[IngestionBatch, list[str]]:
    _validate_filename(filename)
    if len(content) > limits.max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {limits.max_bytes // (1024 * 1024)} MB limit",
        )
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Empty file"
        )

    batch = IngestionBatch(
        organization_id=organization_id,
        created_by_user_id=created_by_user_id,
        batch_uid=uuid.uuid4().hex,
        kind="upload",
        filename=_safe_filename(filename),
        status="processing",
        received_count=0,
        accepted_count=0,
        rejected_count=0,
    )
    db.add(batch)
    await db.commit()
    await db.refresh(batch)

    try:
        result, resolved_format = parse_file(
            content,
            filename=filename,
            fmt=fmt,
            source_hostname=source_hostname,
        )
    except (ParseError, ValueError) as exc:
        batch.status = "failed"
        batch.error_message = str(exc)[:2000]
        batch.completed_at = datetime.now(timezone.utc)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    if result.total_lines > limits.max_lines:
        batch.status = "failed"
        batch.error_message = f"File exceeds {limits.max_lines} line limit"
        batch.completed_at = datetime.now(timezone.utc)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=batch.error_message,
        )

    # Dedup within the upload itself: two identical lines in the same file
    # share an event_uid, so we keep only one and count the rest as dups.
    source_identifier = source_hostname or _safe_filename(filename) or "upload"
    normalized = []
    raw_by_uid: dict[str, str] = {}
    intra_file_duplicates = 0
    for parsed in result.events:
        event = normalization_service.normalize(
            parsed, source_identifier=source_identifier
        )
        if event is None:
            continue
        if event.event_uid in raw_by_uid:
            intra_file_duplicates += 1
            continue
        raw_by_uid[event.event_uid] = normalization_service.sanitize_raw_event(
            parsed.raw
        )
        normalized.append(event)

    inserted_count = await event_service.insert_events(
        db,
        organization_id=organization_id,
        ingestion_batch_id=batch.id,
        events=normalized,
        raw_by_uid=raw_by_uid,
    )

    batch.received_count = result.total_lines
    batch.accepted_count = inserted_count
    batch.rejected_count = (
        result.skipped_count
        + intra_file_duplicates
        + (len(normalized) - inserted_count)
    )
    batch.resolved_format = resolved_format
    batch.status = (
        "completed"
        if batch.rejected_count == 0
        else "partial" if inserted_count > 0 else "failed"
    )
    batch.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(batch)

    logger.info(
        "upload_processed",
        extra={
            "organization_id": str(organization_id),
            "batch_id": str(batch.id),
            "format": resolved_format,
            "received": batch.received_count,
            "accepted": batch.accepted_count,
            "rejected": batch.rejected_count,
        },
    )
    return batch, result.errors


async def list_batches(
    db: AsyncSession, *, organization_id: uuid.UUID, limit: int = 50
) -> list[IngestionBatch]:
    from sqlalchemy import select
    rows = await db.scalars(
        select(IngestionBatch)
        .where(IngestionBatch.organization_id == organization_id)
        .order_by(IngestionBatch.received_at.desc())
        .limit(limit)
    )
    return list(rows.all())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _validate_filename(filename: str) -> None:
    if not filename or len(filename) > 255:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename"
        )
    if "\x00" in filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename"
        )


def _safe_filename(filename: str) -> str:
    """Strip any path components — defence in depth against traversal."""
    # Take basename on both POSIX and Windows separators
    return filename.replace("\\", "/").rsplit("/", 1)[-1][:255]


def _file_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


async def _normalize_and_insert(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    batch_id: uuid.UUID,
    parsed_events: list,
    source_identifier: str,
) -> tuple[int, int]:
    """Shared by upload and collector paths. Returns (inserted, intra_file_dups)."""
    normalized = []
    raw_by_uid: dict[str, str] = {}
    intra_file_duplicates = 0
    for parsed in parsed_events:
        event = normalization_service.normalize(
            parsed, source_identifier=source_identifier
        )
        if event is None:
            continue
        if event.event_uid in raw_by_uid:
            intra_file_duplicates += 1
            continue
        raw_by_uid[event.event_uid] = normalization_service.sanitize_raw_event(
            parsed.raw
        )
        normalized.append(event)

    inserted = await event_service.insert_events(
        db,
        organization_id=organization_id,
        ingestion_batch_id=batch_id,
        events=normalized,
        raw_by_uid=raw_by_uid,
    )
    return inserted, intra_file_duplicates


async def process_collector_batch(
    db: AsyncSession,
    *,
    source: MonitoringSource,
    batch_uid: str,
    raw_lines: list[tuple[str, str | None]],  # (raw_line, file_hint)
    limits: UploadLimits = UploadLimits(),
) -> tuple[IngestionBatch, list[str]]:
    """Idempotent collector batch ingestion.

    If a batch with ``(source_id, batch_uid)`` already exists in a terminal
    state, return the cached row — retries must not double-count.
    """
    existing = await db.scalar(
        select(IngestionBatch).where(
            IngestionBatch.source_id == source.id,
            IngestionBatch.batch_uid == batch_uid,
        )
    )
    if existing is not None and existing.status in ("completed", "partial", "failed"):
        return existing, []

    if existing is None:
        batch = IngestionBatch(
            organization_id=source.organization_id,
            source_id=source.id,
            batch_uid=batch_uid,
            kind="collector",
            status="processing",
        )
        db.add(batch)
        await db.commit()
        await db.refresh(batch)
    else:
        # Crashed mid-processing on a previous attempt — re-enter.
        batch = existing
        batch.status = "processing"
        await db.commit()

    if not raw_lines:
        batch.status = "failed"
        batch.error_message = "Empty batch"
        batch.completed_at = datetime.now(timezone.utc)
        await db.commit()
        return batch, []

    # Join into a single blob and let the existing parser split it back.
    # Each raw_line becomes one line in the blob, so ParseResult.skipped_count
    # maps 1:1 to unparseable inputs.
    blob = "\n".join(line for line, _ in raw_lines).encode("utf-8")
    result = LinuxAuthParser().parse(blob, source_hostname=source.hostname)

    source_identifier = source.hostname or f"src:{source.id}"
    inserted_count, intra_dups = await _normalize_and_insert(
        db,
        organization_id=source.organization_id,
        batch_id=batch.id,
        parsed_events=result.events,
        source_identifier=source_identifier,
    )

    batch.received_count = len(raw_lines)
    batch.accepted_count = inserted_count
    batch.rejected_count = (
        result.skipped_count
        + intra_dups
        + (len(result.events) - inserted_count)
    )
    batch.resolved_format = "linux_auth"
    batch.status = (
        "completed"
        if batch.rejected_count == 0
        else "partial" if inserted_count > 0 else "failed"
    )
    batch.completed_at = datetime.now(timezone.utc)

    # Update source's last_event_at for dashboard "receiving events" indicator.
    source.last_event_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(batch)

    logger.info(
        "collector_batch_processed",
        extra={
            "source_id": str(source.id),
            "batch_uid": batch_uid,
            "received": batch.received_count,
            "accepted": batch.accepted_count,
            "rejected": batch.rejected_count,
        },
    )
    return batch, result.errors