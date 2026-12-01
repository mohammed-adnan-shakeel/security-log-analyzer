"""Turn parser output into NormalizedEvent + compute dedup identifiers.

Centralising this means every ingestion path (upload, API, collector)
produces identical event structure — critical for detection rules to
work regardless of entry point.
"""
import hashlib
import json
from datetime import datetime, timezone

from app.parsers.base import ParsedEvent
from app.schemas.event import (
    EventType,
    NormalizedEvent,
    severity_for,
)

# Keys stripped from event attributes before they are stored. Applied to
# both the ``attributes`` dict and the raw-event sanitisation path so
# accidental secrets in uploaded JSON/CSV never reach the database.
_SENSITIVE_KEYS = {
    "password", "passwd", "pwd", "secret", "token",
    "access_token", "refresh_token", "api_key", "apikey", "authorization",
    "auth", "session_id", "cookie", "set_cookie", "private_key", "secret_key",
}

_MAX_ATTRIBUTES_SERIALIZED = 4000
_MAX_RAW_EVENT_LEN = 2000


def normalize(
    parsed: ParsedEvent, *, source_identifier: str
) -> NormalizedEvent | None:
    """Return a ``NormalizedEvent`` or ``None`` if the input is unusable."""
    timestamp = parsed.timestamp or datetime.now(timezone.utc)
    event_type = _map_event_type(parsed.event_type)
    severity = severity_for(event_type)

    attributes = _sanitize_attributes(parsed.attributes)
    event_uid = _compute_event_uid(
        source_identifier=source_identifier,
        timestamp=timestamp,
        event_type=event_type.value,
        username=parsed.username,
        source_ip=parsed.source_ip,
        message=parsed.message,
    )

    return NormalizedEvent(
        event_uid=event_uid,
        timestamp=timestamp,
        event_type=event_type,
        source_ip=parsed.source_ip,
        destination_ip=parsed.destination_ip,
        username=_bounded(parsed.username, 255),
        hostname=_bounded(parsed.hostname, 255),
        service=_bounded(parsed.service, 64),
        severity=severity,
        message=_bounded(parsed.message, 2000) or "",
        attributes=attributes,
    )


def sanitize_raw_event(raw: str) -> str:
    """Bound the raw evidence and strip obvious secret-looking key=value pairs."""
    if not raw:
        return ""
    # Strip common "key=value" secrets from auth log lines. Auth logs don't
    # contain passwords, but sudo/su failure lines sometimes include
    # authentication tokens in edge cases, and JSON/CSV raws contain
    # structural secrets we must not persist.
    for key in _SENSITIVE_KEYS:
        raw = _redact_kv(raw, key)
    return raw[:_MAX_RAW_EVENT_LEN]


def _redact_kv(text: str, key: str) -> str:
    import re
    # Matches key=VALUE or "key": "value" or 'key': 'value'
    return re.sub(
        rf'(?i)(["\']?{re.escape(key)}["\']?\s*[:=]\s*)("[^"]*"|\'[^\']*\'|\S+)',
        r"\1[REDACTED]",
        text,
    )


def _map_event_type(raw_type: str) -> EventType:
    """Map an arbitrary event-type string to the canonical enum.

    Accepts common synonyms so JSON/CSV exports from different tools land
    on the same event taxonomy.
    """
    if not raw_type:
        return EventType.UNKNOWN
    key = raw_type.strip().lower().replace(" ", "_")
    try:
        return EventType(key)
    except ValueError:
        pass
    aliases = {
        "failed_login": EventType.AUTHENTICATION_FAILURE,
        "failed_auth": EventType.AUTHENTICATION_FAILURE,
        "login_failed": EventType.AUTHENTICATION_FAILURE,
        "auth_failure": EventType.AUTHENTICATION_FAILURE,
        "successful_login": EventType.AUTHENTICATION_SUCCESS,
        "login_success": EventType.AUTHENTICATION_SUCCESS,
        "auth_success": EventType.AUTHENTICATION_SUCCESS,
        "login": EventType.AUTHENTICATION_SUCCESS,
        "sudo": EventType.PRIVILEGE_CHANGE,
        "privilege_escalation": EventType.PRIVILEGE_CHANGE,
        "access_denied": EventType.AUTHORIZATION_FAILURE,
        "permission_denied": EventType.AUTHORIZATION_FAILURE,
    }
    return aliases.get(key, EventType.UNKNOWN)


def _sanitize_attributes(attributes: dict) -> dict:
    if not isinstance(attributes, dict):
        return {}
    cleaned: dict = {}
    for key, value in attributes.items():
        if not isinstance(key, str):
            continue
        if key.lower() in _SENSITIVE_KEYS:
            cleaned[key] = "[REDACTED]"
            continue
        if isinstance(value, dict):
            cleaned[key] = _sanitize_attributes(value)
        elif isinstance(value, (list, tuple)):
            cleaned[key] = [
                _sanitize_attributes(v) if isinstance(v, dict) else _bounded_any(v)
                for v in value[:50]
            ]
        else:
            cleaned[key] = _bounded_any(value)

    serialized = json.dumps(cleaned, default=str)
    if len(serialized) > _MAX_ATTRIBUTES_SERIALIZED:
        return {
            "_truncated": True,
            "_original_size": len(serialized),
        }
    return cleaned


def _bounded_any(value):
    if isinstance(value, str):
        return value[:1000]
    return value


def _bounded(value: str | None, max_len: int) -> str | None:
    if value is None:
        return None
    return value[:max_len]


def _compute_event_uid(
    *,
    source_identifier: str,
    timestamp: datetime,
    event_type: str,
    username: str | None,
    source_ip: str | None,
    message: str,
) -> str:
    """SHA-256 of a canonical event tuple.

    The tuple deliberately excludes ``attributes`` — the same logical
    event with extra tool-specific fields should still deduplicate if it
    is uploaded twice. Message is truncated before hashing so trailing
    whitespace/formatting differences do not defeat dedup.
    """
    payload = "|".join(
        [
            source_identifier or "",
            timestamp.astimezone(timezone.utc).isoformat(),
            event_type,
            username or "",
            source_ip or "",
            (message or "")[:512],
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()