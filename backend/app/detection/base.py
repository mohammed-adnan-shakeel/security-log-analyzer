"""Rule interface + shared types.

Rules are pure logic: given one event and a rule config, decide whether
a detection pattern is complete. They never persist. The detection
service owns persistence, dedup, and evidence linking.
"""
import hashlib
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.security_event import SecurityEvent

# Dedup bucket size — one alert max per (rule, org, grouping) per hour.
# Rationale in module docstring of this file's caller; see Phase 5 notes.
_DEDUP_BUCKET_SECONDS = 3600


@dataclass
class RuleContext:
    rule_id: uuid.UUID
    organization_id: uuid.UUID
    rule_code: str
    threshold: int
    time_window_seconds: int
    severity: str
    conditions: dict


@dataclass
class AlertCandidate:
    rule_id: uuid.UUID
    rule_code: str
    dedup_key: str
    title: str
    description: str
    severity: str
    source_ip: str | None
    username: str | None
    first_seen: datetime
    last_seen: datetime
    evidence_event_ids: list[uuid.UUID]


class DetectionRule(ABC):
    rule_code: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str]
    default_threshold: ClassVar[int]
    default_time_window_seconds: ClassVar[int]
    default_severity: ClassVar[str]
    default_attack_technique: ClassVar[str | None] = None

    def __init__(self, ctx: RuleContext) -> None:
        self.ctx = ctx

    @abstractmethod
    async def evaluate(
        self, db: AsyncSession, event: SecurityEvent
    ) -> AlertCandidate | None:
        """Return a candidate if ``event`` completes the detection pattern."""

    def _dedup_key(self, event_ts: datetime, *parts: str) -> str:
        bucket = int(event_ts.timestamp() // _DEDUP_BUCKET_SECONDS)
        payload = "|".join(
            [self.ctx.rule_code, str(self.ctx.organization_id), *parts, str(bucket)]
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()