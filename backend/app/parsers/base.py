"""Common parser protocol and result container."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass
class ParsedEvent:
    """Intermediate representation, dialect-independent.

    A parser produces ParsedEvents; the normalization service turns them
    into NormalizedEvent rows. Keeping these separate lets each parser
    stay focused on format-specific extraction.
    """

    timestamp: datetime | None
    event_type: str  # raw string — normalization maps to EventType enum
    message: str
    username: str | None = None
    source_ip: str | None = None
    destination_ip: str | None = None
    hostname: str | None = None
    service: str | None = None
    attributes: dict = field(default_factory=dict)
    raw: str = ""


@dataclass
class ParseResult:
    """Outcome of parsing a file. ``errors`` is intentionally bounded."""

    events: list[ParsedEvent] = field(default_factory=list)
    total_lines: int = 0
    parsed_count: int = 0
    skipped_count: int = 0
    errors: list[str] = field(default_factory=list)

    MAX_ERRORS = 100

    def add_error(self, message: str) -> None:
        self.skipped_count += 1
        if len(self.errors) < self.MAX_ERRORS:
            self.errors.append(message)


class ParseError(Exception):
    """Raised only for unrecoverable file-level problems (e.g. bad encoding)."""


class Parser(Protocol):
    def parse(self, content: bytes, *, source_hostname: str | None) -> ParseResult: ...