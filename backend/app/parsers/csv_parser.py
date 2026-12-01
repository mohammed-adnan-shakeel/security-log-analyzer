"""Parser for CSV event exports.

Header names are matched case-insensitively and support a small set of
common aliases (e.g. ``ip`` for ``source_ip``, ``user`` for ``username``).
Unrecognised columns are preserved in ``attributes`` — this is intentional:
the CSV upload path is a lossy format and we want to keep whatever
evidence the exporter provided.
"""
import csv
import io
from datetime import datetime, timezone

from app.parsers.base import ParsedEvent, ParseError, ParseResult

_COLUMN_ALIASES = {
    "timestamp": {"timestamp", "event_timestamp", "time", "datetime"},
    "event_type": {"event_type", "type"},
    "username": {"username", "user", "account"},
    "source_ip": {"source_ip", "src_ip", "ip", "source"},
    "destination_ip": {"destination_ip", "dst_ip", "dest_ip"},
    "hostname": {"hostname", "host", "source_hostname"},
    "service": {"service", "program"},
    "message": {"message", "description", "msg"},
    "severity": {"severity"},
}


class CSVParser:
    def parse(
        self, content: bytes, *, source_hostname: str | None = None
    ) -> ParseResult:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ParseError(f"CSV content is not valid UTF-8: {exc}") from exc

        result = ParseResult()
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ParseError("CSV has no header row")

        # Build column → canonical field map once
        canonical = self._build_column_map(reader.fieldnames)

        for row_idx, row in enumerate(reader, start=1):
            result.total_lines += 1
            if row_idx > 100_000:
                result.add_error("File exceeds 100000 row limit; truncated")
                break
            try:
                parsed = self._to_parsed(row, canonical, source_hostname)
            except ValueError as exc:
                result.add_error(f"Row {row_idx}: {exc}")
                continue
            result.events.append(parsed)
            result.parsed_count += 1
        return result

    @staticmethod
    def _build_column_map(fieldnames: list[str]) -> dict[str, str]:
        canonical: dict[str, str] = {}
        for raw_name in fieldnames:
            if raw_name is None:
                continue
            lowered = raw_name.strip().lower()
            for target, aliases in _COLUMN_ALIASES.items():
                if lowered in aliases:
                    canonical[raw_name] = target
                    break
        return canonical

    def _to_parsed(
        self,
        row: dict,
        canonical: dict[str, str],
        source_hostname: str | None,
    ) -> ParsedEvent:
        values: dict[str, str] = {}
        extra: dict[str, str] = {}
        for col, raw_value in row.items():
            if col is None:
                continue
            target = canonical.get(col)
            if target:
                values[target] = (raw_value or "").strip()
            elif raw_value not in (None, ""):
                extra[col.strip()] = str(raw_value)[:500]

        timestamp = _parse_timestamp(values.get("timestamp"))
        if timestamp is None:
            raise ValueError("missing or invalid timestamp column")

        event_type = values.get("event_type") or "unknown"
        message = values.get("message") or ""

        return ParsedEvent(
            timestamp=timestamp,
            event_type=event_type,
            message=message[:2000],
            username=values.get("username") or None,
            source_ip=values.get("source_ip") or None,
            destination_ip=values.get("destination_ip") or None,
            hostname=values.get("hostname") or source_hostname,
            service=values.get("service") or None,
            attributes=extra,
            raw=str(row)[:2000],
        )


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        normalised = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalised)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)