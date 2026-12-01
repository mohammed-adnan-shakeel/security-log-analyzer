"""Normalized security-event schema shared by all parsers and APIs."""
import uuid
from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EventType(str, Enum):
    AUTHENTICATION_SUCCESS = "authentication_success"
    AUTHENTICATION_FAILURE = "authentication_failure"
    AUTHENTICATION_FAILURE_INVALID_USER = "authentication_failure_invalid_user"
    AUTHORIZATION_FAILURE = "authorization_failure"
    PRIVILEGE_CHANGE = "privilege_change"
    SESSION_STARTED = "session_started"
    SESSION_ENDED = "session_ended"
    INFORMATIONAL = "informational"
    UNKNOWN = "unknown"


class Severity(str, Enum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# Static baseline severity by event type. Detection rules in Phase 5 will
# escalate individual events into high/critical *alerts* — event severity
# remains the intrinsic classification of the raw observation.
_SEVERITY_BY_TYPE: dict[EventType, Severity] = {
    EventType.AUTHENTICATION_SUCCESS: Severity.INFO,
    EventType.AUTHENTICATION_FAILURE: Severity.LOW,
    EventType.AUTHENTICATION_FAILURE_INVALID_USER: Severity.LOW,
    EventType.AUTHORIZATION_FAILURE: Severity.LOW,
    EventType.PRIVILEGE_CHANGE: Severity.MEDIUM,
    EventType.SESSION_STARTED: Severity.INFO,
    EventType.SESSION_ENDED: Severity.INFO,
    EventType.INFORMATIONAL: Severity.INFO,
    EventType.UNKNOWN: Severity.INFO,
}


def severity_for(event_type: EventType) -> Severity:
    return _SEVERITY_BY_TYPE.get(event_type, Severity.INFO)


class NormalizedEvent(BaseModel):
    """One event after parsing and normalization, ready for persistence."""

    model_config = ConfigDict(extra="forbid")

    event_uid: str = Field(min_length=8, max_length=64)
    timestamp: datetime
    event_type: EventType
    source_ip: str | None = Field(default=None, max_length=45)
    destination_ip: str | None = Field(default=None, max_length=45)
    username: str | None = Field(default=None, max_length=255)
    hostname: str | None = Field(default=None, max_length=255)
    service: str | None = Field(default=None, max_length=64)
    severity: Severity
    message: str = Field(max_length=2000)
    attributes: dict = Field(default_factory=dict)

    @field_validator("timestamp")
    @classmethod
    def _require_tz(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# Event query API schemas
# ---------------------------------------------------------------------------
class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_uid: str
    event_timestamp: datetime
    received_at: datetime
    event_type: str
    source_ip: str | None
    destination_ip: str | None
    username: str | None
    hostname: str | None
    service: str | None
    severity: str
    message: str | None
    normalized_data: dict


class EventListResponse(BaseModel):
    items: list[EventResponse]
    total: int
    limit: int
    offset: int