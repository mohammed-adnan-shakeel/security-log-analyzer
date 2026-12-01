
"""SQLite-backed checkpoint + event queue.

Two logical stores share one SQLite file for simplicity. SQLite serializes
writes anyway; at collector volumes (few writes/second) contention is
irrelevant. If that ever changes, split into two files.
"""

import sqlite3
import threading
import uuid

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


_SCHEMA = """
CREATE TABLE IF NOT EXISTS checkpoints (
    path        TEXT PRIMARY KEY,
    inode       INTEGER NOT NULL,
    offset      INTEGER NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pending_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_uid   TEXT NOT NULL,
    raw_line    TEXT NOT NULL,
    file_hint   TEXT,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_pending_batch ON pending_events(batch_uid);
"""


@dataclass
class Checkpoint:
    path: str
    inode: int
    offset: int


@dataclass
class PendingBatch:
    batch_uid: str
    events: list[tuple[str, str | None]]


class CollectorState:
    def __init__(self, state_dir: Path) -> None:
        state_dir.mkdir(parents=True, exist_ok=True)

        self._db_path = state_dir / "collector.db"
        self._lock = threading.RLock()

        self._conn = sqlite3.connect(
            str(self._db_path),
            isolation_level=None,
            check_same_thread=False,
        )

        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.executescript(_SCHEMA)

    # ------------------------------ checkpoints

    def get_checkpoint(self, path: str) -> Checkpoint | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT path, inode, offset FROM checkpoints WHERE path = ?",
                (path,),
            ).fetchone()

            return Checkpoint(*row) if row else None

    def save_checkpoint(self, path: str, inode: int, offset: int) -> None:
        now = datetime.now(timezone.utc).isoformat()

        with self._lock:
            self._conn.execute(
                "INSERT INTO checkpoints (path, inode, offset, updated_at) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(path) DO UPDATE SET "
                "inode=excluded.inode, "
                "offset=excluded.offset, "
                "updated_at=excluded.updated_at",
                (path, inode, offset, now),
            )

    # ------------------------------ queue

    def queue_size(self) -> int:
        with self._lock:
            return self._conn.execute(
                "SELECT COUNT(*) FROM pending_events"
            ).fetchone()[0]

    def enqueue(
        self,
        lines: list[tuple[str, str | None]],
        max_size: int,
    ) -> int:
        """Insert a batch atomically. Returns 0 if the queue is full."""

        if not lines:
            return 0

        batch_uid = uuid.uuid4().hex
        now = datetime.now(timezone.utc).isoformat()

        with self._lock:
            current_size = self._conn.execute(
                "SELECT COUNT(*) FROM pending_events"
            ).fetchone()[0]

            if current_size + len(lines) > max_size:
                return 0

            self._conn.execute("BEGIN")

            try:
                self._conn.executemany(
                    "INSERT INTO pending_events "
                    "(batch_uid, raw_line, file_hint, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    [
                        (batch_uid, line, hint, now)
                        for line, hint in lines
                    ],
                )

                self._conn.execute("COMMIT")

            except Exception:
                self._conn.execute("ROLLBACK")
                raise

        return len(lines)

    def next_batch(self) -> PendingBatch | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT batch_uid FROM pending_events "
                "GROUP BY batch_uid ORDER BY MIN(id) LIMIT 1"
            ).fetchone()

            if not row:
                return None

            batch_uid = row[0]

            events = self._conn.execute(
                "SELECT raw_line, file_hint FROM pending_events "
                "WHERE batch_uid = ? ORDER BY id",
                (batch_uid,),
            ).fetchall()

            return PendingBatch(
                batch_uid=batch_uid,
                events=[(r[0], r[1]) for r in events],
            )

    def delete_batch(self, batch_uid: str) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM pending_events WHERE batch_uid = ?",
                (batch_uid,),
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()
