"""PASSWORD_SPRAY — one source trying many distinct accounts.

Distinct from brute force: spray targets *breadth* (many accounts, few
attempts each) to evade lockout thresholds. Detection counts distinct
usernames rather than raw failure count.
"""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.detection.base import AlertCandidate, DetectionRule
from app.models.security_event import SecurityEvent

_FAILURE_TYPES = (
    "authentication_failure",
    "authentication_failure_invalid_user",
)


class PasswordSprayRule(DetectionRule):
    rule_code = "PASSWORD_SPRAY"
    name = "Password Spraying"
    description = (
        "Failed authentication attempts against multiple distinct accounts "
        "from a single source IP within a time window."
    )
    default_threshold = 10
    default_time_window_seconds = 600
    default_severity = "high"
    default_attack_technique = "T1110.003"

    async def evaluate(
        self, db: AsyncSession, event: SecurityEvent
    ) -> AlertCandidate | None:
        if event.event_type not in _FAILURE_TYPES:
            return None
        if not event.source_ip:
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
                SecurityEvent.event_timestamp >= window_start,
                SecurityEvent.event_timestamp <= event.event_timestamp,
                SecurityEvent.username.is_not(None),
            )
            .order_by(SecurityEvent.event_timestamp)
        )
        matching = list(rows.all())
        distinct_accounts = {e.username for e in matching}
        if len(distinct_accounts) < self.ctx.threshold:
            return None

        return AlertCandidate(
            rule_id=self.ctx.rule_id,
            rule_code=self.ctx.rule_code,
            dedup_key=self._dedup_key(event.event_timestamp, event.source_ip),
            title=f"Password spraying from {event.source_ip}",
            description=(
                f"Failed logins against {len(distinct_accounts)} distinct "
                f"accounts from {event.source_ip} within "
                f"{self.ctx.time_window_seconds}s "
                f"(threshold {self.ctx.threshold})."
            ),
            severity=self.ctx.severity,
            source_ip=event.source_ip,
            username=None,  # spray is source-centric, not account-centric
            first_seen=matching[0].event_timestamp,
            last_seen=matching[-1].event_timestamp,
            evidence_event_ids=[e.id for e in matching],
        )