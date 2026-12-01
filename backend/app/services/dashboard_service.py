"""Aggregated dashboard metrics — one round-trip per refresh."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert
from app.models.monitoring_source import MonitoringSource
from app.models.security_event import SecurityEvent
from app.schemas.alert import AlertResponse
from app.schemas.dashboard import (
    DashboardOverviewResponse,
    IpCount,
    TrendBucket,
)
from app.services.source_service import ONLINE_THRESHOLD_SECONDS

# Alerts in these statuses are considered "closed" and excluded from
# the open_alerts count. Matches the analyst-facing workflow defined in
# the report §8.3.
_CLOSED_STATUSES = ("resolved", "false_positive")

_TOP_IPS_LIMIT = 10
_RECENT_ALERTS_LIMIT = 5


async def get_overview(
    db: AsyncSession,
    *,
    organization_id,
    hours: int = 24,
    trend_hours: int = 24,
) -> DashboardOverviewResponse:
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=hours)
    trend_since = now - timedelta(hours=trend_hours)

    total_events = await db.scalar(
        select(func.count())
        .select_from(SecurityEvent)
        .where(SecurityEvent.organization_id == organization_id)
    )
    events_last_24h = await db.scalar(
        select(func.count())
        .select_from(SecurityEvent)
        .where(
            SecurityEvent.organization_id == organization_id,
            SecurityEvent.event_timestamp >= since,
        )
    )
    total_alerts = await db.scalar(
        select(func.count())
        .select_from(Alert)
        .where(Alert.organization_id == organization_id)
    )
    open_alerts = await db.scalar(
        select(func.count())
        .select_from(Alert)
        .where(
            Alert.organization_id == organization_id,
            Alert.status.notin_(_CLOSED_STATUSES),
        )
    )

    sev_rows = await db.execute(
        select(Alert.severity, func.count())
        .where(Alert.organization_id == organization_id)
        .group_by(Alert.severity)
    )
    alerts_by_severity: dict[str, int] = {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
    }
    for sev, cnt in sev_rows.all():
        if sev in alerts_by_severity:
            alerts_by_severity[sev] = int(cnt)

    sources_total = await db.scalar(
        select(func.count())
        .select_from(MonitoringSource)
        .where(MonitoringSource.organization_id == organization_id)
    )
    heartbeat_cutoff = now - timedelta(seconds=ONLINE_THRESHOLD_SECONDS)
    sources_online = await db.scalar(
        select(func.count())
        .select_from(MonitoringSource)
        .where(
            MonitoringSource.organization_id == organization_id,
            MonitoringSource.last_heartbeat >= heartbeat_cutoff,
        )
    )

    ip_rows = await db.execute(
        select(SecurityEvent.source_ip, func.count().label("c"))
        .where(
            SecurityEvent.organization_id == organization_id,
            SecurityEvent.source_ip.is_not(None),
            SecurityEvent.event_timestamp >= since,
        )
        .group_by(SecurityEvent.source_ip)
        .order_by(func.count().desc())
        .limit(_TOP_IPS_LIMIT)
    )
    top_ips = [IpCount(ip=ip, count=int(cnt)) for ip, cnt in ip_rows.all() if ip]

    trend_rows = await _trend_rows(db, organization_id, trend_since)

    recent_rows = await db.scalars(
        select(Alert)
        .where(Alert.organization_id == organization_id)
        .order_by(Alert.created_at.desc())
        .limit(_RECENT_ALERTS_LIMIT)
    )
    recent_alerts = [AlertResponse.model_validate(a) for a in recent_rows.all()]

    return DashboardOverviewResponse(
        total_events=int(total_events or 0),
        total_alerts=int(total_alerts or 0),
        open_alerts=int(open_alerts or 0),
        alerts_by_severity=alerts_by_severity,
        events_last_24h=int(events_last_24h or 0),
        sources_total=int(sources_total or 0),
        sources_online=int(sources_online or 0),
        top_source_ips=top_ips,
        event_trend=trend_rows,
        recent_alerts=recent_alerts,
    )


async def _trend_rows(
    db: AsyncSession, organization_id, since: datetime
) -> list[TrendBucket]:
    """Hour-bucketed event counts. Dialect-aware so tests run on SQLite."""
    dialect = db.bind.dialect.name if db.bind is not None else "postgresql"
    if dialect == "postgresql":
        bucket_expr = func.date_trunc("hour", SecurityEvent.event_timestamp)
    elif dialect == "sqlite":
        # Match the storage format SQLAlchemy uses for DateTime on SQLite
        # (ISO text). Produces "2026-11-30T10:00:00Z"; parsed below.
        bucket_expr = func.strftime(
            "%Y-%m-%dT%H:00:00Z", SecurityEvent.event_timestamp
        )
    else:
        # Fallback: unbucketed timestamps. Non-critical — only affects
        # chart granularity on unsupported dialects.
        bucket_expr = SecurityEvent.event_timestamp

    result = await db.execute(
        select(bucket_expr.label("b"), func.count())
        .where(
            SecurityEvent.organization_id == organization_id,
            SecurityEvent.event_timestamp >= since,
        )
        .group_by(bucket_expr)
        .order_by(bucket_expr)
    )

    buckets: list[TrendBucket] = []
    for bucket_val, cnt in result.all():
        if isinstance(bucket_val, str):
            try:
                ts = datetime.fromisoformat(
                    bucket_val.replace("Z", "+00:00")
                )
            except ValueError:
                continue
        elif isinstance(bucket_val, datetime):
            ts = bucket_val
        else:
            continue
        buckets.append(TrendBucket(bucket=bucket_val if isinstance(bucket_val, datetime) else ts, count=int(cnt)))
    return buckets