"""SSH_BRUTE_FORCE — repeated failed logins from one source to one account."""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.detection.base import AlertCandidate, DetectionRule
from app.models.security_event import SecurityEvent

_FAILURE_TYPES = (
    "authentication_failure",
    "authentication_failure_invalid_user",
)


class BruteForceRule(DetectionRule):
    rule_code = "SSH_BRUTE_FORCE"
    name = "SSH Brute Force"
    description = (
        "Repeated failed authentication attempts from a single source IP "
        "against a single account within a time window."
    )
    default_threshold = 5
    default_time_window_seconds = 300
    default_severity = "high"
    default_attack_technique = "T1110.001"

    async def evaluate(
        self, db: AsyncSession, event: SecurityEvent
    ) -> AlertCandidate | None:
        if event.event_type not in _FAILURE_TYPES:
            return None
        if not event.source_ip or not event.username:
            return None

        window_start = event.event_timestamp - timedelta(
            seconds=self.ctx.time_window_seconds
        )
        rows = await db.scalars(
            select(SecurityEvent)
            .where(
                SecurityEvent.organization_id == self.ctx.organization_id,
                SecurityEvent.event_type.in_(_FAILURE_TYPES),
                SecurityEvent.source_ip == event.source_ip,
                SecurityEvent.username == event.username,
                SecurityEvent.event_timestamp >= window_start,
                SecurityEvent.event_timestamp <= event.event_timestamp,
            )
            .order_by(SecurityEvent.event_timestamp)
        )
        matching = list(rows.all())
        if len(matching) < self.ctx.threshold:
            return None

        return AlertCandidate(
            rule_id=self.ctx.rule_id,
            rule_code=self.ctx.rule_code,
            dedup_key=self._dedup_key(
                event.event_timestamp, event.source_ip, event.username
            ),
            title=f"SSH brute force against '{event.username}'",
            description=(
                f"{len(matching)} failed logins for '{event.username}' from "
                f"{event.source_ip} within {self.ctx.time_window_seconds}s "
                f"(threshold {self.ctx.threshold})."
            ),
            severity=self.ctx.severity,
            source_ip=event.source_ip,
            username=event.username,
            first_seen=matching[0].event_timestamp,
            last_seen=matching[-1].event_timestamp,
            evidence_event_ids=[e.id for e in matching],
        )