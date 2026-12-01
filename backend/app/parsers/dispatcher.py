"""Select a parser based on explicit hint or filename/content heuristics."""
from app.parsers.base import ParseResult
from app.parsers.csv_parser import CSVParser
from app.parsers.json_parser import JSONParser
from app.parsers.linux_auth import LinuxAuthParser

_ALLOWED_FORMATS = {"auto", "linux_auth", "json", "csv"}


def parse_file(
    content: bytes,
    *,
    filename: str | None,
    fmt: str = "auto",
    source_hostname: str | None = None,
) -> tuple[ParseResult, str]:
    """Return ``(result, resolved_format)``.

    A bad ``fmt`` value raises ``ValueError`` — callers should validate
    before reaching this point.
    """
    if fmt not in _ALLOWED_FORMATS:
        raise ValueError(f"Unsupported format: {fmt}")

    resolved = fmt
    if resolved == "auto":
        resolved = _detect(content, filename)

    if resolved == "linux_auth":
        return LinuxAuthParser().parse(content, source_hostname=source_hostname), resolved
    if resolved == "json":
        return JSONParser().parse(content, source_hostname=source_hostname), resolved
    if resolved == "csv":
        return CSVParser().parse(content, source_hostname=source_hostname), resolved
    raise ValueError(f"Unresolved format: {resolved}")


def _detect(content: bytes, filename: str | None) -> str:
    if filename:
        lowered = filename.lower()
        if lowered.endswith((".json", ".ndjson")):
            return "json"
        if lowered.endswith(".csv"):
            return "csv"
        if lowered.endswith((".log", ".txt")):
            # .log/.txt could still be a JSON or CSV export named .txt —
            # peek at the first non-whitespace character.
            pass

    head = content[:4096].lstrip()
    if not head:
        return "linux_auth"
    first = head[:1]
    if first in (b"[", b"{"):
        return "json"
    # Try a cheap CSV sniff: two or more commas in the first line
    first_line = head.split(b"\n", 1)[0]
    if first_line.count(b",") >= 2:
        return "csv"
    return "linux_auth"