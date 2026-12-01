"""Orchestrates: pending events → rule evaluation → alert upsert."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.detection import (
    AlertCandidate,
    RULE_REGISTRY,
    RuleContext,
)
from app.models.alert import Alert
from app.models.alert_event import AlertEvent
from app.models.detection_rule import DetectionRule
from app.models.security_event import SecurityEvent

logger = get_logger(__name__)

_BATCH_SIZE = 100


async def get_active_rules(
    db: AsyncSession, organization_id: uuid.UUID
) -> list:
    """Load enabled rules for an org, instantiated with their config."""
    rows = await db.scalars(
        select(DetectionRule).where(
            DetectionRule.organization_id == organization_id,
            DetectionRule.enabled.is_(True),
        )
    )
    instances = []
    for row in rows.all():
        cls = RULE_REGISTRY.get(row.rule_code)
        if cls is None:
            logger.warning(
                "unknown_rule_code", extra={"rule_code": row.rule_code}
            )
            continue
        ctx = RuleContext(
            rule_id=row.id,
            organization_id=row.organization_id,
            rule_code=row.rule_code,
            threshold=row.threshold,
            time_window_seconds=row.time_window_seconds,
            severity=row.severity,
            conditions=row.conditions or {},
        )
        instances.append(cls(ctx))
    return instances


async def evaluate_event(
    db: AsyncSession,
    event: SecurityEvent,
    rules: list | None = None,
) -> list[Alert]:
    """Run active rules against one event. Returns created/updated alerts.

    Rule exceptions are caught and logged. Rules can be supplied by the
    caller to avoid reloading the same configuration for every event.
    """
    if rules is None:
        rules = await get_active_rules(db, event.organization_id)

    touched: list[Alert] = []
    for rule in rules:
        try:
            candidate = await rule.evaluate(db, event)
        except Exception:  # noqa: BLE001
            logger.exception(
                "rule_evaluation_failed",
                extra={
                    "rule_code": rule.rule_code,
                    "event_id": str(event.id),
                },
            )
            continue

        if candidate is None:
            continue

        alert = await _upsert_alert(db, event.organization_id, candidate)
        touched.append(alert)

    return touched


async def process_pending(db: AsyncSession, limit: int = _BATCH_SIZE) -> int:
    """Fetch unprocessed events, evaluate, mark processed. Returns count."""
    rows = await db.scalars(
        select(SecurityEvent)
        .where(SecurityEvent.processed_at.is_(None))
        .order_by(SecurityEvent.received_at)
        .limit(limit)
    )
    events = list(rows.all())
    if not events:
        return 0

    # Cache rules separately for each organization in this batch.
    rules_by_org: dict[uuid.UUID, list] = {}

    for event in events:
        org_id = event.organization_id

        if org_id not in rules_by_org:
            rules_by_org[org_id] = await get_active_rules(db, org_id)

        await evaluate_event(db, event, rules=rules_by_org[org_id])
        event.processed_at = datetime.now(timezone.utc)

    # Preserve the single-commit transaction boundary.
    await db.commit()
    logger.info("detection_batch_processed", extra={"count": len(events)})
    return len(events)

# ---------------------------------------------------------------------------
# Alert persistence
# ---------------------------------------------------------------------------
async def _upsert_alert(
    db: AsyncSession,
    organization_id: uuid.UUID,
    candidate: AlertCandidate,
) -> Alert:
    existing = await db.scalar(
        select(Alert).where(Alert.dedup_key == candidate.dedup_key)
    )
    if existing is not None:
        # Extend evidence window; keep status analyst-controlled.
        if candidate.first_seen < existing.first_seen:
            existing.first_seen = candidate.first_seen
        if candidate.last_seen > existing.last_seen:
            existing.last_seen = candidate.last_seen
        await _link_evidence(db, existing.id, candidate.evidence_event_ids)
        await _recount_events(db, existing.id)
        await db.flush()
        return existing

    alert = Alert(
        organization_id=organization_id,
        rule_id=candidate.rule_id,
        rule_code=candidate.rule_code,
        title=candidate.title,
        description=candidate.description,
        severity=candidate.severity,
        status="new",
        dedup_key=candidate.dedup_key,
        source_ip=candidate.source_ip,
        username=candidate.username,
        first_seen=candidate.first_seen,
        last_seen=candidate.last_seen,
        event_count=0,
    )
    db.add(alert)
    await db.flush()
    await _link_evidence(db, alert.id, candidate.evidence_event_ids)
    await _recount_events(db, alert.id)
    return alert


async def _link_evidence(
    db: AsyncSession, alert_id: uuid.UUID, event_ids: list[uuid.UUID]
) -> None:
    if not event_ids:
        return
    unique_ids = list({*event_ids})
    existing = await db.scalars(
        select(AlertEvent.event_id).where(
            AlertEvent.alert_id == alert_id,
            AlertEvent.event_id.in_(unique_ids),
        )
    )
    already = set(existing.all())
    for eid in unique_ids:
        if eid in already:
            continue
        db.add(AlertEvent(alert_id=alert_id, event_id=eid))
    await db.flush()


async def _recount_events(db: AsyncSession, alert_id: uuid.UUID) -> None:
    count = await db.scalar(
        select(func.count())
        .select_from(AlertEvent)
        .where(AlertEvent.alert_id == alert_id)
    )
    await db.execute(
        Alert.__table__.update()
        .where(Alert.id == alert_id)
        .values(event_count=int(count or 0))
    )