"""Bench infrastructure: config, timing, seeding, output formatting.

Design: this module has NO knowledge of specific benchmarks. It provides:

  - ``BenchConfig``         — tunable parameters
  - ``time_sync/async``     — repeat + measure + percentile
  - ``BenchStats``          — dataclass carrying results
  - ``percentile``          — pure function, unit-tested separately
  - ``seed_database``       — creates an isolated org + N events + M alerts
  - ``reset_schema``        — drop + recreate (dangerous, gated by --reset)
  - ``print_table``         — markdown output

The benchmarks themselves live in ``benchmarks.py`` and consume these.
"""
from __future__ import annotations

import statistics
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.collector_keys import generate_collector_key, hash_collector_key
from app.core.security import create_access_token, hash_password
from app.detection.seeds import DEFAULT_RULE_SEEDS
from app.models.alert import Alert
from app.models.collector_credential import CollectorCredential
from app.models.detection_rule import DetectionRule
from app.models.ingestion_batch import IngestionBatch
from app.models.monitoring_source import MonitoringSource
from app.models.organization import Organization, OrganizationMember
from app.models.security_event import SecurityEvent
from app.models.user import User

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
@dataclass
class BenchConfig:
    events: int = 100_000
    alerts: int = 1_000
    sources: int = 50
    batches: int = 500
    iterations: int = 10
    warmup: int = 2
    concurrent: int = 10
    upload_batch_size: int = 1_000
    batch_size: int = 100

    def validate(self) -> None:
        positive_fields = (
            "events",
            "alerts",
            "sources",
            "batches",
            "iterations",
            "concurrent",
            "upload_batch_size",
            "batch_size",
        )

        for name in positive_fields:
            value = getattr(self, name)
            if value <= 0:
                raise ValueError(
                    f"BenchConfig.{name} must be > 0, got {value}"
                )

        if self.warmup < 0:
            raise ValueError(
                f"BenchConfig.warmup must be >= 0, got {self.warmup}"
            )

        if self.warmup >= self.iterations:
            raise ValueError("warmup must be < iterations")
    

# ---------------------------------------------------------------------------
# Timing
# ---------------------------------------------------------------------------
@dataclass
class BenchStats:
    name: str
    iterations: int
    p50_ms: float
    p95_ms: float
    p99_ms: float
    mean_ms: float
    throughput_label: str | None = None  # e.g. "22.1 k-events/s"

    def as_row(self) -> list[str]:
        return [
            self.name,
            str(self.iterations),
            f"{self.p50_ms:.2f}",
            f"{self.p95_ms:.2f}",
            f"{self.p99_ms:.2f}",
            self.throughput_label or "—",
        ]


def percentile(sorted_values: list[float], p: float) -> float:
    """Percentile p (0..100) of sorted numeric list.

    Uses linear interpolation between the two nearest ranks (same as
    numpy.percentile default). Returns 0.0 for empty input.
    """
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (len(sorted_values) - 1) * (p / 100.0)
    lo = int(rank)
    hi = min(lo + 1, len(sorted_values) - 1)
    frac = rank - lo
    return sorted_values[lo] * (1 - frac) + sorted_values[hi] * frac


async def time_async(
    name: str,
    coro_fn: Callable[[], Awaitable[Any]],
    *,
    iterations: int,
    warmup: int,
    throughput_count: int | None = None,
    throughput_unit: str = "events/s",
) -> BenchStats:
    """Run ``coro_fn`` ``iterations`` times after ``warmup``; return stats."""
    for _ in range(warmup):
        await coro_fn()

    samples: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        await coro_fn()
        samples.append((time.perf_counter() - start) * 1000.0)

    samples.sort()
    mean = statistics.fmean(samples)

    throughput_label: str | None = None
    if throughput_count is not None and mean > 0:
        rate = throughput_count / (mean / 1000.0)
        if rate >= 1000:
            throughput_label = f"{rate / 1000:.1f} k-{throughput_unit}"
        else:
            throughput_label = f"{rate:.1f} {throughput_unit}"

    return BenchStats(
        name=name,
        iterations=iterations,
        p50_ms=percentile(samples, 50),
        p95_ms=percentile(samples, 95),
        p99_ms=percentile(samples, 99),
        mean_ms=mean,
        throughput_label=throughput_label,
    )


# ---------------------------------------------------------------------------
# Seeding
# ---------------------------------------------------------------------------
@dataclass
class SeededOrg:
    org_id: uuid.UUID
    user_id: uuid.UUID
    access_token: str
    source_id: uuid.UUID
    collector_key: str
    pending_event_ids: list[uuid.UUID] = field(default_factory=list)


_SAMPLE_MESSAGE = (
    "Failed password for admin from 192.0.2.15 port 54321 ssh2"
)
_EVENT_TYPES = [
    "authentication_failure",
    "authentication_success",
    "privilege_change",
    "session_started",
    "session_ended",
    "informational",
]
_SEVERITIES = ["info", "low", "medium", "high", "critical"]


async def seed_database(db: AsyncSession, config: BenchConfig) -> SeededOrg:
    """Create an isolated org with ``config.events`` events, ``config.alerts``
    alerts, etc. All records are unique to this org.

    Uses bulk ``insert().values([...])`` per table to seed 100k events in a
    few seconds on Postgres.
    """
    config.validate()

    # --- User + org + membership + sources + rules -------------------------
    user = User(
        email=f"bench-{uuid.uuid4().hex[:8]}@bench.local",
        password_hash=hash_password("bench-only-not-a-real-password"),
        full_name="Bench User",
    )
    db.add(user)
    await db.flush()

    org = Organization(name=f"Bench-{uuid.uuid4().hex[:8]}")
    db.add(org)
    await db.flush()

    db.add(
        OrganizationMember(
            organization_id=org.id, user_id=user.id, role="admin"
        )
    )

    for i in range(config.sources):
        db.add(
            MonitoringSource(
                organization_id=org.id,
                name=f"bench-src-{i}",
                hostname=f"bench-{i}.local",
                platform="linux",
            )
        )

    for seed in DEFAULT_RULE_SEEDS:
        db.add(DetectionRule(organization_id=org.id, **seed))

    await db.flush()

    # --- Source + collector credential (for batch-ingest bench) -----------
    source = MonitoringSource(
        organization_id=org.id,
        name="bench-collector",
        hostname="bench-collector.local",
        platform="linux",
    )
    db.add(source)
    await db.flush()

    raw_key, key_hash, key_prefix = generate_collector_key()
    db.add(
        CollectorCredential(
            source_id=source.id, key_hash=key_hash, key_prefix=key_prefix
        )
    )

    await db.commit()

        # --- Bulk events -------------------------------------------------------
    now = datetime.now(timezone.utc)
    chunk_size = 1_000

    # Insert events in chunks to limit memory usage and SQL parameters.
    for chunk_start in range(0, config.events, chunk_size):
        chunk_end = min(chunk_start + chunk_size, config.events)

        event_rows = [
            {
                "id": uuid.uuid4(),
                "organization_id": org.id,
                "source_id": None,
                "ingestion_batch_id": None,
                "event_uid": f"bench-{uuid.uuid4().hex}",
                "event_timestamp": now - timedelta(seconds=i % 86_400),
                "received_at": now,
                "event_type": _EVENT_TYPES[i % len(_EVENT_TYPES)],
                "source_ip": f"198.51.100.{(i % 100) + 1}",
                "destination_ip": None,
                "username": f"user-{i % 50}",
                "hostname": "bench-host",
                "service": "sshd",
                "severity": _SEVERITIES[i % len(_SEVERITIES)],
                "message": _SAMPLE_MESSAGE,
                "raw_event": _SAMPLE_MESSAGE,
                "normalized_data": {"attributes": {}},
                "created_at": now,
                "processed_at": now,
            }
            for i in range(chunk_start, chunk_end)
        ]

        await db.execute(insert(SecurityEvent), event_rows)
        await db.commit()

    # --- Bulk alerts -------------------------------------------------------
    rule_ids = list(
        (
            await db.execute(
                text("SELECT id FROM detection_rules WHERE organization_id = :o"),
                {"o": org.id},
            )
        ).scalars()
    )
    if not rule_ids:
        raise RuntimeError("seed failed: no detection_rules for org")

    alert_rows = []
    for i in range(config.alerts):
        rule_id = rule_ids[i % len(rule_ids)]
        alert_rows.append(
            {
                "id": uuid.uuid4(),
                "organization_id": org.id,
                "rule_id": rule_id,
                "rule_code": f"RULE_{i % 4}",
                "title": f"Bench alert {i}",
                "description": "Seeded alert for benchmarking.",
                "severity": _SEVERITIES[i % len(_SEVERITIES)],
                "status": "new" if i % 3 == 0 else "investigating",
                "dedup_key": f"bench-dedup-{uuid.uuid4().hex}",
                "source_ip": f"198.51.100.{(i % 100) + 1}",
                "username": f"user-{i % 50}",
                "first_seen": now - timedelta(seconds=i),
                "last_seen": now,
                "event_count": (i % 20) + 1,
                "created_at": now - timedelta(seconds=i),
                "updated_at": now,
            }
        )
    if alert_rows:
        await db.execute(insert(Alert).values(alert_rows))
        await db.commit()

    # --- Bulk ingestion batches -------------------------------------------
    batch_rows = []
    for i in range(config.batches):
        batch_rows.append(
            {
                "id": uuid.uuid4(),
                "organization_id": org.id,
                "source_id": None,
                "created_by_user_id": user.id,
                "batch_uid": f"bench-batch-{uuid.uuid4().hex}",
                "kind": "upload",
                "filename": f"bench-{i}.log",
                "resolved_format": "linux_auth",
                "received_count": 100,
                "accepted_count": 100,
                "rejected_count": 0,
                "status": "completed",
                "error_message": None,
                "received_at": now - timedelta(seconds=i),
                "completed_at": now,
            }
        )
    if batch_rows:
        await db.execute(insert(IngestionBatch).values(batch_rows))
        await db.commit()

    return SeededOrg(
        org_id=org.id,
        user_id=user.id,
        access_token=create_access_token(subject=str(user.id)),
        source_id=source.id,
        collector_key=raw_key,
    )


async def reset_schema(db: AsyncSession) -> None:
    """Drop and recreate ALL tables. Destructive — caller must warn."""
    from app.models import Base

    await db.execute(text("DROP SCHEMA public CASCADE"))
    await db.execute(text("CREATE SCHEMA public"))
    await db.commit()

    # Create tables via metadata (migrations should have run first in prod,
    # but bench reset is a dev tool — direct create_all is fine)
    from app.database.connection import engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
_HEADERS = [
    "Benchmark",
    "Iter",
    "p50 (ms)",
    "p95 (ms)",
    "p99 (ms)",
    "Throughput",
]


def print_table(results: list[BenchStats]) -> None:
    rows = [r.as_row() for r in results]
    widths = [
        max(len(_HEADERS[i]), *(len(row[i]) for row in rows))
        for i in range(len(_HEADERS))
    ]

    def _line(cells: list[str]) -> str:
        return "| " + " | ".join(c.ljust(widths[i]) for i, c in enumerate(cells)) + " |"

    print()
    print(_line(_HEADERS))
    print("|" + "|".join("-" * (w + 2) for w in widths) + "|")
    for row in rows:
        print(_line(row))
    print()