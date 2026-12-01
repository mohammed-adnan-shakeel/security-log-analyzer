import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentMembership
from app.database.connection import get_db
from app.models.security_event import SecurityEvent
from app.schemas.event import EventListResponse, EventResponse
from app.services import event_service

router = APIRouter(
    prefix="/organizations/{org_id}/events", tags=["events"]
)

# Same set as Severity enum in app/schemas/event.py — duplicated here as a
# literal so a bad query param can return 422 with a clear message.
_VALID_SEVERITIES = {"info", "low", "medium", "high", "critical"}


@router.get("", response_model=EventListResponse)
async def list_events(
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    event_type: str | None = None,
    source_ip: str | None = None,
    username: str | None = None,
    severity: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> EventListResponse:
    if severity is not None and severity not in _VALID_SEVERITIES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid severity filter: {severity!r}",
        )
    items, total = await event_service.list_events(
        db,
        organization_id=membership.organization_id,
        limit=limit,
        offset=offset,
        event_type=event_type,
        source_ip=source_ip,
        username=username,
        severity=severity,
        since=since,
        until=until,
    )
    return EventListResponse(
        items=[EventResponse.model_validate(e) for e in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{event_id}", response_model=EventResponse)
async def get_event(
    event_id: uuid.UUID,
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EventResponse:
    event = await db.get(SecurityEvent, event_id)
    if event is None or event.organization_id != membership.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        )
    return EventResponse.model_validate(event)