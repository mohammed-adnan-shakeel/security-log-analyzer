"""Parser for structured JSON / NDJSON event uploads.

Accepted shapes:
  - JSON array of event objects
  - JSON object with an ``events`` array
  - NDJSON: one event object per line (detected when the array form fails)

Each object may supply fields matching the normalized event schema. The
parser is deliberately strict about types but lenient about missing
optional fields, and it rejects objects without a timestamp — an event
with no time reference is not investigable.
"""
import json
from datetime import datetime, timezone

from app.parsers.base import ParsedEvent, ParseError, ParseResult

_MAX_OBJECTS = 100_000


class JSONParser:
    def parse(
        self, content: bytes, *, source_hostname: str | None = None
    ) -> ParseResult:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ParseError(f"JSON content is not valid UTF-8: {exc}") from exc

        result = ParseResult()
        objects = self._load_objects(text, result)
        for raw_obj in objects:
            result.total_lines += 1
            try:
                parsed = self._to_parsed(raw_obj, source_hostname)
            except ValueError as exc:
                result.add_error(f"Event rejected: {exc}")
                continue
            result.events.append(parsed)
            result.parsed_count += 1
        return result

    def _load_objects(self, text: str, result: ParseResult) -> list[dict]:
        stripped = text.lstrip()
        if not stripped:
            return []
        if stripped[0] == "[" or stripped[0] == "{":
            try:
                payload = json.loads(text)
            except json.JSONDecodeError:
                payload = None
            if isinstance(payload, list):
                return payload[:_MAX_OBJECTS]
            if isinstance(payload, dict) and isinstance(payload.get("events"), list):
                return payload["events"][:_MAX_OBJECTS]

        # NDJSON fallback
        objects: list[dict] = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if len(objects) >= _MAX_OBJECTS:
                result.add_error(f"File exceeds {_MAX_OBJECTS} event limit; truncated")
                break
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                result.add_error(f"Invalid JSON on line: {exc}")
                continue
            if not isinstance(obj, dict):
                result.add_error("NDJSON line is not an object")
                continue
            objects.append(obj)
        return objects

    def _to_parsed(
        self, obj: dict, source_hostname: str | None
    ) -> ParsedEvent:
        timestamp = _parse_timestamp(obj.get("timestamp") or obj.get("event_timestamp"))
        if timestamp is None:
            raise ValueError("missing or invalid timestamp")

        event_type = (
            obj.get("event_type") or obj.get("type") or "unknown"
        )
        if not isinstance(event_type, str):
            raise ValueError("event_type must be a string")

        message = obj.get("message") or obj.get("description") or ""
        if not isinstance(message, str):
            message = str(message)

        # Anything not part of the well-known set is preserved in attributes
        # so investigators keep the full original context.
        known = {"timestamp", "event_timestamp", "event_type", "type", "message",
                 "description", "username", "user", "source_ip", "src_ip",
                 "destination_ip", "dst_ip", "hostname", "host",
                 "service", "event_id", "event_uid"}
        attributes = {k: v for k, v in obj.items() if k not in known}

        return ParsedEvent(
            timestamp=timestamp,
            event_type=event_type,
            message=message[:2000],
            username=_str_or_none(obj.get("username") or obj.get("user")),
            source_ip=_str_or_none(obj.get("source_ip") or obj.get("src_ip")),
            destination_ip=_str_or_none(
                obj.get("destination_ip") or obj.get("dst_ip")
            ),
            hostname=_str_or_none(obj.get("hostname") or obj.get("host"))
            or source_hostname,
            service=_str_or_none(obj.get("service")),
            attributes=attributes,
            raw=json.dumps(obj, default=str)[:2000],
        )


def _parse_timestamp(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        try:
            normalised = value.replace("Z", "+00:00")
            dt = datetime.fromisoformat(normalised)
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    return None


def _str_or_none(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value or None
    return None