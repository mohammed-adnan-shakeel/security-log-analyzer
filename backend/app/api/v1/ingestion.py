from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentMembership, CurrentSource
from app.database.connection import get_db
from app.schemas.ingestion import CollectorBatchRequest, CollectorBatchResponse, IngestionBatchResponse, UploadResponse
from app.services import ingestion_service

router = APIRouter(prefix="/ingest", tags=["ingestion"])


@router.post(
    "/organizations/{org_id}/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a historical log file scoped to an organization",
)
async def upload_file(
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File(description="Log file to ingest")],
    format: Annotated[
        Literal["auto", "linux_auth", "json", "csv"],
        Form(description="Parser hint; auto uses filename + content sniffing"),
    ] = "auto",
    source_hostname: Annotated[str | None, Form()] = None,
) -> UploadResponse:
    content = await file.read()
    batch, errors = await ingestion_service.process_upload(
        db,
        organization_id=membership.organization_id,
        created_by_user_id=membership.user_id,
        filename=file.filename or "upload.log",
        content=content,
        fmt=format,
        source_hostname=source_hostname,
    )
    return UploadResponse(
        batch=IngestionBatchResponse.model_validate(batch),
        error_sample=errors[:20],
    )


@router.get(
    "/organizations/{org_id}/batches",
    response_model=list[IngestionBatchResponse],
    summary="List ingestion batches for an organization",
)
async def list_batches(
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[IngestionBatchResponse]:
    rows = await ingestion_service.list_batches(
        db, organization_id=membership.organization_id, limit=limit
    )
    return [IngestionBatchResponse.model_validate(r) for r in rows]

@router.post(
    "/batch",
    response_model=CollectorBatchResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Collector batch ingestion",
)
async def collector_batch(
    payload: CollectorBatchRequest,
    source: CurrentSource,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CollectorBatchResponse:
    supported = {"linux_auth"}

    for idx, event in enumerate(payload.events):
        if event.format not in supported:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"events[{idx}].format={event.format!r} is not supported",
            )

    raw_lines = [
        (event.raw_line, event.file_hint)
        for event in payload.events
    ]

    batch, errors = await ingestion_service.process_collector_batch(
        db,
        source=source,
        batch_uid=payload.batch_uid,
        raw_lines=raw_lines,
    )

    return CollectorBatchResponse(
        batch=IngestionBatchResponse.model_validate(batch),
        error_sample=errors[:20],
    )