"""Read new lines from a log file, using checkpoints + inode tracking.

Log rotation detection:
  - inode changes → file was replaced (rename + create) → reset offset to 0
  - file shrinks → file was truncated in-place → reset offset to 0

Partial lines (no trailing newline) are not returned until the line is
complete on a subsequent read — prevents splitting a syslog line across
two batches.
"""
import os
from pathlib import Path

from sla_collector.logging_setup import JSONFormatter  # noqa: F401 — for IDE
import logging

from sla_collector.state import Checkpoint, CollectorState

logger = logging.getLogger(__name__)

_MAX_LINE_LEN = 4096  # guard against pathological inputs


class FileTailer:
    def __init__(self, path: str, state: CollectorState) -> None:
        self.path = Path(path)
        self.state = state

    def read_new_lines(self) -> tuple[list[tuple[str, str | None]], int, int] | None:
        """Return ``(lines, new_offset, new_inode)`` or ``None`` if nothing new.

        Does NOT update the checkpoint — caller must call ``commit`` after
        successfully enqueueing the lines.
        """
        try:
            stat = os.stat(self.path)
        except FileNotFoundError:
            return None
        except OSError as exc:
            logger.warning("tailer_stat_error", extra={"path": str(self.path), "error": str(exc)})
            return None

        cp = self.state.get_checkpoint(str(self.path))
        offset = 0
        if cp is not None and cp.inode == stat.st_ino and stat.st_size >= cp.offset:
            offset = cp.offset
        elif cp is not None:
            logger.info(
                "tailer_reset",
                extra={"path": str(self.path), "reason": "inode_or_size_change"},
            )

        if stat.st_size == offset:
            return None

        try:
            with open(self.path, "rb") as fh:
                fh.seek(offset)
                chunk = fh.read()
        except OSError as exc:
            logger.warning("tailer_read_error", extra={"path": str(self.path), "error": str(exc)})
            return None

        # Only process complete lines; leave a partial trailing line for later.
        last_nl = chunk.rfind(b"\n")
        if last_nl == -1:
            return None
        complete = chunk[:last_nl]
        new_offset = offset + last_nl + 1

        lines: list[tuple[str, str | None]] = []
        for raw in complete.split(b"\n"):
            if not raw:
                continue
            decoded = raw.removesuffix(b"\r")[:_MAX_LINE_LEN].decode(
                "utf-8", errors="replace"
            )
            lines.append((decoded, str(self.path)))

        if not lines:
            return None
        return lines, new_offset, stat.st_ino

    def commit(self, inode: int, offset: int) -> None:
        self.state.save_checkpoint(str(self.path), inode, offset)