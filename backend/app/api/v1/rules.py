import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentMembership, require_role
from app.core.audit import write_audit
from app.database.connection import get_db
from app.models.detection_rule import DetectionRule
from app.schemas.detection_rule import (
    DetectionRuleResponse,
    DetectionRuleUpdateRequest,
)

router = APIRouter(
    prefix="/organizations/{org_id}/rules", tags=["rules"]
)


@router.get("", response_model=list[DetectionRuleResponse])
async def list_rules(
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[DetectionRuleResponse]:
    rows = await db.scalars(
        select(DetectionRule)
        .where(DetectionRule.organization_id == membership.organization_id)
        .order_by(DetectionRule.rule_code)
    )
    return [DetectionRuleResponse.model_validate(r) for r in rows.all()]


@router.get("/{rule_id}", response_model=DetectionRuleResponse)
async def get_rule(
    rule_id: uuid.UUID,
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DetectionRuleResponse:
    rule = await _load_rule(db, membership.organization_id, rule_id)
    return DetectionRuleResponse.model_validate(rule)


@router.patch("/{rule_id}", response_model=DetectionRuleResponse)
async def update_rule(
    rule_id: uuid.UUID,
    payload: DetectionRuleUpdateRequest,
    request: Request,
    _admin: Annotated[object, Depends(require_role("admin"))],
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DetectionRuleResponse:
    rule = await _load_rule(db, membership.organization_id, rule_id)
    changes: dict = payload.model_dump(exclude_unset=True)
    if payload.enabled is not None:
        rule.enabled = payload.enabled
    if payload.threshold is not None:
        rule.threshold = payload.threshold
    if payload.time_window_seconds is not None:
        rule.time_window_seconds = payload.time_window_seconds
    if payload.severity is not None:
        rule.severity = payload.severity
    await db.commit()
    await db.refresh(rule)
    await write_audit(
        db,
        action="rule.update",
        request=request,
        user_id=membership.user_id,
        organization_id=membership.organization_id,
        resource_type="detection_rule",
        resource_id=rule.id,
        metadata={"rule_code": rule.rule_code, "changes": changes},
    )
    return DetectionRuleResponse.model_validate(rule)


async def _load_rule(
    db: AsyncSession, organization_id: uuid.UUID, rule_id: uuid.UUID
) -> DetectionRule:
    rule = await db.scalar(
        select(DetectionRule).where(
            DetectionRule.id == rule_id,
            DetectionRule.organization_id == organization_id,
        )
    )
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        )
    return rule