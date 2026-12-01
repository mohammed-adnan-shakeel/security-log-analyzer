import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentMembership, CurrentUser
from app.database.connection import get_db
from app.models.organization import Organization
from app.schemas.organization import (
    MemberResponse,
    OrganizationCreateRequest,
    OrganizationResponse,
)
from app.services import organization_service

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post(
    "",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization(
    payload: OrganizationCreateRequest,
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrganizationResponse:
    org = await organization_service.create_organization(
        db, current_user, payload.name
    )
    return OrganizationResponse(
        id=org.id, name=org.name, created_at=org.created_at, role="admin"
    )


@router.get("", response_model=list[OrganizationResponse])
async def list_organizations(
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[OrganizationResponse]:
    rows = await organization_service.list_user_organizations(db, current_user)
    return [
        OrganizationResponse(
            id=org.id, name=org.name, created_at=org.created_at, role=role
        )
        for org, role in rows
    ]


@router.get("/{org_id}", response_model=OrganizationResponse)
async def get_organization(
    org_id: uuid.UUID,
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrganizationResponse:
    org = await db.get(Organization, org_id)
    # `membership` guarantees org exists; the lookup above is defensive.
    assert org is not None
    return OrganizationResponse(
        id=org.id, name=org.name, created_at=org.created_at, role=membership.role
    )


@router.get("/{org_id}/members", response_model=list[MemberResponse])
async def list_organization_members(
    org_id: uuid.UUID,
    _membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[MemberResponse]:
    members = await organization_service.list_members(db, org_id)
    return [
        MemberResponse(
            user_id=m.user_id,
            email=m.user.email,
            full_name=m.user.full_name,
            role=m.role,
            created_at=m.created_at,
        )
        for m in members
    ]