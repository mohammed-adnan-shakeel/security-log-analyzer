import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentMembership
from app.core.audit import write_audit
from app.database.connection import get_db
from app.models.alert import ALERT_STATUSES
from app.schemas.alert import (
    AlertListResponse,
    AlertResponse,
    AlertStatusUpdateRequest,
    AlertTimelineItem,
    AlertTimelineResponse,
)
from app.schemas.event import EventResponse
from app.services import alert_service

router = APIRouter(
    prefix="/organizations/{org_id}/alerts", tags=["alerts"]
)


@router.get("", response_model=AlertListResponse)
async def list_alerts(
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    severity: str | None = None,
    rule_code: str | None = None,
    source_ip: str | None = None,
    username: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> AlertListResponse:
    if status_filter is not None and status_filter not in ALERT_STATUSES:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="Invalid status filter")
    items, total = await alert_service.list_alerts(
        db,
        organization_id=membership.organization_id,
        limit=limit,
        offset=offset,
        alert_status=status_filter,
        severity=severity,
        rule_code=rule_code,
        source_ip=source_ip,
        username=username,
        since=since,
        until=until,
    )
    return AlertListResponse(
        items=[AlertResponse.model_validate(a) for a in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{alert_id}", response_model=AlertResponse)
async def get_alert(
    alert_id: uuid.UUID,
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AlertResponse:
    alert = await alert_service.get_alert(
        db, organization_id=membership.organization_id, alert_id=alert_id
    )
    return AlertResponse.model_validate(alert)


@router.patch("/{alert_id}", response_model=AlertResponse)
async def update_alert_status(
    alert_id: uuid.UUID,
    payload: AlertStatusUpdateRequest,
    request: Request,
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AlertResponse:
    alert = await alert_service.get_alert(
        db, organization_id=membership.organization_id, alert_id=alert_id
    )
    previous_status = alert.status
    alert = await alert_service.update_status(db, alert, payload.status)
    await write_audit(
        db,
        action="alert.status_update",
        request=request,
        user_id=membership.user_id,
        organization_id=membership.organization_id,
        resource_type="alert",
        resource_id=alert.id,
        metadata={
            "old_status": previous_status,
            "new_status": payload.status,
            "rule_code": alert.rule_code,
        },
    )
    return AlertResponse.model_validate(alert)


@router.get("/{alert_id}/timeline", response_model=AlertTimelineResponse)
async def get_alert_timeline(
    alert_id: uuid.UUID,
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AlertTimelineResponse:
    alert = await alert_service.get_alert(
        db, organization_id=membership.organization_id, alert_id=alert_id
    )
    pairs = await alert_service.get_timeline(db, alert)
    return AlertTimelineResponse(
        alert=AlertResponse.model_validate(alert),
        items=[
            AlertTimelineItem(
                event=EventResponse.model_validate(ev), linked_at=linked_at
            )
            for ev, linked_at in pairs
        ],
    )