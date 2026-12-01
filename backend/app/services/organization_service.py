import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.detection.seeds import DEFAULT_RULE_SEEDS
from app.models.detection_rule import DetectionRule
from app.models.organization import Organization, OrganizationMember
from app.models.user import User


async def create_organization(
    db: AsyncSession, user: User, name: str
) -> Organization:
    existing = await db.scalar(select(Organization).where(Organization.name == name))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Organization name already taken",
        )
    org = Organization(name=name)
    db.add(org)
    await db.flush()
    db.add(
        OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role="admin",
        )
    )
    # Seed default detection rules — transactionally atomic with org creation.
    for seed in DEFAULT_RULE_SEEDS:
        db.add(DetectionRule(organization_id=org.id, **seed))
    await db.commit()
    await db.refresh(org)
    return org


async def list_user_organizations(
    db: AsyncSession, user: User
) -> list[tuple[Organization, str]]:
    rows = (
        await db.execute(
            select(Organization, OrganizationMember.role)
            .join(
                OrganizationMember,
                OrganizationMember.organization_id == Organization.id,
            )
            .where(OrganizationMember.user_id == user.id)
            .order_by(Organization.created_at)
        )
    ).all()
    return [(org, role) for org, role in rows]


async def get_membership(
    db: AsyncSession, user_id: uuid.UUID, org_id: uuid.UUID
) -> OrganizationMember | None:
    return await db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id == user_id,
        )
    )


async def list_members(
    db: AsyncSession, org_id: uuid.UUID
) -> list[OrganizationMember]:
    result = await db.scalars(
        select(OrganizationMember)
        .where(OrganizationMember.organization_id == org_id)
        .options(selectinload(OrganizationMember.user))
        .order_by(OrganizationMember.created_at)
    )
    return list(result.all())