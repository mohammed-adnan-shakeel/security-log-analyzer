"""PRIVILEGE_CHANGE — privilege escalation to a privileged account.

Only fires when the parsed event carries enough information to judge
escalation (``attributes.target_user`` from sudo lines) AND the target
is a privileged account AND the actor differs from the target. Log
parser in Phase 3 categorises sudo commands as ``privilege_change``;
this rule narrows that to the actual escalation case, keeping noise out.
"""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.detection.base import AlertCandidate, DetectionRule
from app.models.security_event import SecurityEvent

_PRIVILEGED_TARGETS = {"root", "wheel", "sudo", "admin"}


def _target_user(event: SecurityEvent) -> str | None:
    if not event.normalized_data:
        return None
    attrs = event.normalized_data.get("attributes") or {}
    value = attrs.get("target_user")
    return str(value).lower() if value else None


class PrivilegeChangeRule(DetectionRule):
    rule_code = "PRIVILEGE_CHANGE"
    name = "Privilege Escalation"
    description = (
        "A non-privileged account acquired access to a privileged account "
        "(via sudo, su, or equivalent), indicating potential lateral "
        "movement or unauthorised escalation."
    )
    default_threshold = 1
    default_time_window_seconds = 300
    default_severity = "high"
    default_attack_technique = "T1548"

    async def evaluate(
        self, db: AsyncSession, event: SecurityEvent
    ) -> AlertCandidate | None:
        if event.event_type != "privilege_change":
            return None
        actor = event.username
        target = _target_user(event)
        if not actor or not target:
            return None
        if target not in _PRIVILEGED_TARGETS:
            return None
        if actor.lower() == target:
            return None  # root running sudo — not escalation

        window_start = event.event_timestamp - timedelta(
            seconds=self.ctx.time_window_seconds
        )
        rows = await db.scalars(
            select(SecurityEvent)
            .where(
                SecurityEvent.organization_id == self.ctx.organization_id,
                SecurityEvent.event_type == "privilege_change",
                SecurityEvent.username == actor,
                SecurityEvent.event_timestamp >= window_start,
                SecurityEvent.event_timestamp <= event.event_timestamp,
            )
            .order_by(SecurityEvent.event_timestamp)
        )
        matching = [e for e in rows.all() if _target_user(e) == target]
        if len(matching) < self.ctx.threshold:
            return None

        return AlertCandidate(
            rule_id=self.ctx.rule_id,
            rule_code=self.ctx.rule_code,
            dedup_key=self._dedup_key(event.event_timestamp, actor, target),
            title=f"Privilege escalation: '{actor}' → '{target}'",
            description=(
                f"'{actor}' acquired privileges of '{target}' on "
                f"{event.hostname or 'unknown host'} "
                f"({len(matching)} event(s) in "
                f"{self.ctx.time_window_seconds}s)."
            ),
            severity=self.ctx.severity,
            source_ip=event.source_ip,
            username=actor,
            first_seen=matching[0].event_timestamp,
            last_seen=matching[-1].event_timestamp,
            evidence_event_ids=[e.id for e in matching],
        )