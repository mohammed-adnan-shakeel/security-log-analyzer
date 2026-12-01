from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentMembership
from app.database.connection import get_db
from app.schemas.dashboard import DashboardOverviewResponse
from app.services import dashboard_service

router = APIRouter(
    prefix="/organizations/{org_id}/dashboard", tags=["dashboard"]
)


@router.get("", response_model=DashboardOverviewResponse)
async def overview(
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
    hours: Annotated[int, Query(ge=1, le=168)] = 24,
    trend_hours: Annotated[int, Query(ge=1, le=168)] = 24,
) -> DashboardOverviewResponse:
    return await dashboard_service.get_overview(
        db,
        organization_id=membership.organization_id,
        hours=hours,
        trend_hours=trend_hours,
    )