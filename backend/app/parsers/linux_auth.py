"""Parser for Linux /var/log/auth.log and /var/log/secure.

Handles BSD syslog (``Mon DD HH:MM:SS``), BSD-with-year, and RFC 5424
ISO 8601 timestamps. Year is inferred from ``reference_time`` when absent,
with a wrap-back adjustment so "Dec 31" seen in "Jan 1" is not treated as
eleven months in the future.

The parser is deliberately lenient: lines that do not match a known
pattern are still emitted as ``informational`` events if they have a
recognisable syslog prefix. Lines with no timestamp prefix are skipped
and counted as errors. This preserves evidence for investigation without
treating garbage as security-relevant.
"""
import re
from datetime import datetime, timedelta, timezone

from app.parsers.base import ParsedEvent, ParseError, ParseResult

_MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}

# Syslog prefixes, in priority order (most specific first).
_PREFIX_PATTERNS = [
    # RFC 5424 / ISO 8601: 2026-11-29T10:30:00(.123456)?(Z|+HH:MM)
    re.compile(
        r"^(?P<iso>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?"
        r"(?:Z|[+-]\d{2}:?\d{2}))\s+"
        r"(?P<host>[\w\-.]+)\s+"
        r"(?P<process>[\w\-.]+)(?:\[(?P<pid>\d+)\])?:\s+(?P<msg>.*)$"
    ),
    # BSD with year: Nov 29 2026 10:30:00 host proc[pid]: msg
    re.compile(
        r"^(?P<month>\w{3})\s+(?P<day>\d{1,2})\s+(?P<year>\d{4})\s+"
        r"(?P<time>\d{2}:\d{2}:\d{2})\s+"
        r"(?P<host>[\w\-.]+)\s+"
        r"(?P<process>[\w\-.]+)(?:\[(?P<pid>\d+)\])?:\s+(?P<msg>.*)$"
    ),
    # Classic BSD: Nov 29 10:30:00 host proc[pid]: msg
    re.compile(
        r"^(?P<month>\w{3})\s+(?P<day>\d{1,2})\s+"
        r"(?P<time>\d{2}:\d{2}:\d{2})\s+"
        r"(?P<host>[\w\-.]+)\s+"
        r"(?P<process>[\w\-.]+)(?:\[(?P<pid>\d+)\])?:\s+(?P<msg>.*)$"
    ),
]

# Message-body classifiers.
_FAILED_PASSWORD = re.compile(
    r"Failed (?:password|publickey|keyboard-interactive/pam) for "
    r"(?P<invalid>invalid user )?(?P<user>[\w.\-@\\]+) "
    r"from (?P<ip>\S+) port (?P<port>\d+)"
)
_ACCEPTED = re.compile(
    r"Accepted (?:password|publickey|keyboard-interactive/pam) for "
    r"(?P<user>[\w.\-@\\]+) "
    r"from (?P<ip>\S+) port (?P<port>\d+)"
)
_INVALID_USER = re.compile(
    r"Invalid user (?P<user>[\w.\-@\\]+) from (?P<ip>\S+) port (?P<port>\d+)"
)
_PAM_AUTH_FAILURE = re.compile(
    r"pam_unix\((?P<service>[\w\-]+):auth\): authentication failure; "
    r"logname=(?P<logname>\S*) uid=(?P<uid>\d+) euid=(?P<euid>\d+) "
    r"tty=(?P<tty>\S*) ruser=(?P<ruser>\S*) rhost=(?P<rhost>\S*) "
    r"user=(?P<user>\S+)"
)
_PAM_SESSION_OPEN = re.compile(
    r"pam_unix\((?P<service>[\w\-]+):session\): session opened for user "
    r"(?P<user>\S+)"
)
_PAM_SESSION_CLOSE = re.compile(
    r"pam_unix\((?P<service>[\w\-]+):session\): session closed for user "
    r"(?P<user>\S+)"
)
_SUDO_COMMAND = re.compile(
    r"^(?P<actor>\S+) : TTY=(?P<tty>\S+) ; PWD=(?P<pwd>\S+) ; "
    r"USER=(?P<target>\S+) ; COMMAND=(?P<command>.+)$"
)
_SUDO_AUTH_FAIL = re.compile(
    r"pam_unix\(sudo:auth\): authentication failure"
)

# Hard cap on per-line length to prevent pathological inputs blowing up
# regex backtracking / memory. Real syslog lines are well under this.
_MAX_LINE_LEN = 4096


class LinuxAuthParser:
    """Lenient, streaming-friendly parser for Linux auth logs."""

    def __init__(self, reference_time: datetime | None = None) -> None:
        self._reference_time = reference_time or datetime.now(timezone.utc)
        self._current_year = self._reference_time.year

    # ------------------------------------------------------------------ api
    def parse(
        self, content: bytes, *, source_hostname: str | None = None
    ) -> ParseResult:
        try:
            text = content.decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001 — decode is total for utf-8; defensive
            raise ParseError(f"Could not decode file as UTF-8: {exc}") from exc

        result = ParseResult()
        for raw_line in text.splitlines():
            result.total_lines += 1
            line = raw_line[:_MAX_LINE_LEN] if len(raw_line) > _MAX_LINE_LEN else raw_line
            if not line.strip():
                continue
            try:
                parsed = self._parse_line(line)
            except Exception as exc:  # noqa: BLE001 — one bad line must not abort a file
                result.add_error(f"Line parse error: {type(exc).__name__}: {exc}")
                continue
            if parsed is None:
                result.add_error("Unrecognised log line prefix")
                continue
            if source_hostname and parsed.hostname is None:
                parsed.hostname = source_hostname
            result.events.append(parsed)
            result.parsed_count += 1
        return result

    # ------------------------------------------------------------ internals
    def _parse_line(self, line: str) -> ParsedEvent | None:
        for pattern in _PREFIX_PATTERNS:
            match = pattern.match(line)
            if match is None:
                continue
            groups = match.groupdict()
            timestamp = self._resolve_timestamp(groups)
            msg = groups["msg"]
            hostname = groups.get("host")
            service = (groups.get("process") or "").split("[", 1)[0] or None
            return self._classify(
                message=msg,
                timestamp=timestamp,
                hostname=hostname,
                service=service,
                raw=line,
            )
        return None

    def _resolve_timestamp(self, groups: dict) -> datetime | None:
        iso = groups.get("iso")
        if iso:
            # Normalise "Z" to "+00:00" and tolerate "+HHMM".
            normalised = iso.replace("Z", "+00:00")
            if re.search(r"[+-]\d{4}$", normalised):
                normalised = normalised[:-2] + ":" + normalised[-2:]
            try:
                return datetime.fromisoformat(normalised).astimezone(timezone.utc)
            except ValueError:
                return None

        month_str = groups.get("month")
        day_str = groups.get("day")
        time_str = groups.get("time")
        if not (month_str and day_str and time_str):
            return None

        month = _MONTHS.get(month_str)
        if month is None:
            return None

        year = self._current_year
        if groups.get("year"):
            try:
                year = int(groups["year"])
            except ValueError:
                year = self._current_year

        try:
            hour, minute, second = (int(x) for x in time_str.split(":"))
            candidate = datetime(
                year, month, int(day_str), hour, minute, second, tzinfo=timezone.utc
            )
        except (ValueError, TypeError):
            return None

        # If the resolved timestamp is "in the future" relative to the
        # reference, treat it as last year (syslog has no year, so Dec 31
        # observed on Jan 1 belongs to the previous year).
        if not groups.get("year"):
            # Allow up to 1 day of clock skew, then wrap.
            if candidate > self._reference_time + timedelta(days=1):
                candidate = candidate.replace(year=year - 1)
        return candidate

    def _classify(
        self,
        *,
        message: str,
        timestamp: datetime | None,
        hostname: str | None,
        service: str | None,
        raw: str,
    ) -> ParsedEvent:
        attributes: dict = {}
        if service:
            attributes["syslog_service"] = service

        # SSH failed password (both real and invalid users)
        if m := _FAILED_PASSWORD.search(message):
            attributes["port"] = m["port"]
            if m["invalid"]:
                return self._make(
                    "authentication_failure_invalid_user",
                    message, timestamp, hostname, service,
                    username=m["user"], source_ip=_clean_ip(m["ip"]),
                    attributes=attributes, raw=raw,
                )
            return self._make(
                "authentication_failure",
                message, timestamp, hostname, service,
                username=m["user"], source_ip=_clean_ip(m["ip"]),
                attributes=attributes, raw=raw,
            )

        # SSH accepted login
        if m := _ACCEPTED.search(message):
            attributes["port"] = m["port"]
            return self._make(
                "authentication_success",
                message, timestamp, hostname, service,
                username=m["user"], source_ip=_clean_ip(m["ip"]),
                attributes=attributes, raw=raw,
            )

        # Naked "Invalid user" line (precursor to Failed password)
        if m := _INVALID_USER.search(message):
            attributes["port"] = m["port"]
            return self._make(
                "authentication_failure_invalid_user",
                message, timestamp, hostname, service,
                username=m["user"], source_ip=_clean_ip(m["ip"]),
                attributes=attributes, raw=raw,
            )

        # PAM auth failure (sshd, sudo, login, etc.)
        if m := _PAM_AUTH_FAILURE.search(message):
            attributes["pam_service"] = m["service"]
            attributes["tty"] = m["tty"]
            return self._make(
                "authentication_failure",
                message, timestamp, hostname, service,
                username=m["user"] or None,
                source_ip=_clean_ip(m["rhost"]),
                attributes=attributes, raw=raw,
            )

        # PAM session opened / closed
        if m := _PAM_SESSION_OPEN.search(message):
            return self._make(
                "session_started",
                message, timestamp, hostname, service,
                username=m["user"], attributes=attributes, raw=raw,
            )
        if m := _PAM_SESSION_CLOSE.search(message):
            return self._make(
                "session_ended",
                message, timestamp, hostname, service,
                username=m["user"], attributes=attributes, raw=raw,
            )

        # Sudo command — privilege change evidence
        if m := _SUDO_COMMAND.search(message):
            attributes["target_user"] = m["target"]
            attributes["command"] = m["command"][:500]
            return self._make(
                "privilege_change",
                message, timestamp, hostname, service,
                username=m["actor"], attributes=attributes, raw=raw,
            )

        # Sudo auth failure
        if _SUDO_AUTH_FAIL.search(message):
            return self._make(
                "authentication_failure",
                message, timestamp, hostname, service,
                attributes=attributes, raw=raw,
            )

        # Anything else with a recognised syslog prefix
        return self._make(
            "informational",
            message, timestamp, hostname, service,
            attributes=attributes, raw=raw,
        )

    @staticmethod
    def _make(
        event_type: str,
        message: str,
        timestamp: datetime | None,
        hostname: str | None,
        service: str | None,
        *,
        username: str | None = None,
        source_ip: str | None = None,
        attributes: dict | None = None,
        raw: str,
    ) -> ParsedEvent:
        return ParsedEvent(
            timestamp=timestamp,
            event_type=event_type,
            message=message[:2000],
            username=username,
            source_ip=source_ip,
            hostname=hostname,
            service=service,
            attributes=attributes or {},
            raw=raw[:2000],
        )


def _clean_ip(value: str | None) -> str | None:
    """Syslog renders "no source" as empty string; strip residual dashes."""
    if value is None:
        return None
    value = value.strip()
    if not value or value in {"-", "?"}:
        return None
    return value[:45]