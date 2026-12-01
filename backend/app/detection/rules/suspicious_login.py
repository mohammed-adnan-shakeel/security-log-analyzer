"""LOGIN_AFTER_FAILURE — successful login preceded by multiple failures.

The success is the trigger; preceding failures are the pattern. Correlated
by (source_ip, username) so a successful login from a *different* IP
after failures does not match — that's a different attacker scenario.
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


class SuspiciousLoginRule(DetectionRule):
    rule_code = "LOGIN_AFTER_FAILURE"
    name = "Failed Logins Followed by Success"
    description = (
        "Successful authentication preceded by multiple failures for the "
        "same account from the same source IP. Strong indicator of "
        "credential compromise after brute force or spraying."
    )
    default_threshold = 3
    default_time_window_seconds = 600
    default_severity = "high"
    default_attack_technique = "T1078"

    async def evaluate(
        self, db: AsyncSession, event: SecurityEvent
    ) -> AlertCandidate | None:
        if event.event_type != "authentication_success":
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
        failures = list(rows.all())
        if len(failures) < self.ctx.threshold:
            return None

        evidence_ids = [f.id for f in failures] + [event.id]
        return AlertCandidate(
            rule_id=self.ctx.rule_id,
            rule_code=self.ctx.rule_code,
            dedup_key=self._dedup_key(
                event.event_timestamp, event.source_ip, event.username
            ),
            title=f"Successful login after failures: '{event.username}'",
            description=(
                f"'{event.username}' authenticated successfully from "
                f"{event.source_ip} after {len(failures)} failures in "
                f"{self.ctx.time_window_seconds}s."
            ),
            severity=self.ctx.severity,
            source_ip=event.source_ip,
            username=event.username,
            first_seen=failures[0].event_timestamp,
            last_seen=event.event_timestamp,
            evidence_event_ids=evidence_ids,
        )