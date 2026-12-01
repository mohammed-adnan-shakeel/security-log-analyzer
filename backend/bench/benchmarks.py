"""Individual benchmarks — one function per §15.4 criterion.

All functions take an ``httpx.AsyncClient`` and the seeded org/credentials.
The client is configured with ``ASGITransport`` so calls go through the real
FastAPI app in-process (no network hop, no port conflict).

The benchmarks measure *the backend path*: routing → dependency injection →
Pydantic validation → SQLAlchemy → PostgreSQL → response serialization.
Network latency is intentionally excluded — it's a deployment concern, not
an application concern.
"""
from __future__ import annotations

import asyncio
import uuid

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.security_event import SecurityEvent
from app.services import detection_service
from bench.lib import BenchConfig, BenchStats, SeededOrg, time_async


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Sample payloads
# ---------------------------------------------------------------------------
def _linux_auth_log(event_count: int) -> bytes:
    lines = []
    for i in range(event_count):
        lines.append(
            f"Nov 30 10:00:{i % 60:02d} bench-host sshd[1]: Failed password "
            f"for user-{i % 50} from 198.51.100.{(i % 100) + 1} port {10_000 + i} ssh2"
        )
    return ("\n".join(lines) + "\n").encode("utf-8")


def _batch_payload(event_count: int) -> dict:
    return {
        "batch_uid": uuid.uuid4().hex,
        "events": [
            {
                "format": "linux_auth",
                "raw_line": (
                    f"Nov 30 10:00:{i % 60:02d} bench-host sshd[1]: Failed password "
                    f"for user-{i} from 198.51.100.{i + 1} port {10_000 + i} ssh2"
                ),
                "file_hint": "/var/log/auth.log",
            }
            for i in range(event_count)
        ],
    }


# ---------------------------------------------------------------------------
# 1. Upload endpoint — single-shot 1000-event log
# ---------------------------------------------------------------------------
async def bench_upload_single(
    client: AsyncClient, org_id: uuid.UUID, token: str, config: BenchConfig
) -> BenchStats:
    log_bytes = _linux_auth_log(config.upload_batch_size)
    seq = iter(range(10_000))

    async def _one() -> None:
        # Each upload gets a fresh source_hostname so event_uid dedup
        # doesn't discard (which would defeat the measurement).
        hostname = f"bench-{next(seq)}"
        resp = await client.post(
            f"/api/v1/ingest/organizations/{org_id}/upload",
            headers=_auth(token),
            files={"file": ("auth.log", log_bytes, "text/plain")},
            data={"format": "linux_auth", "source_hostname": hostname},
        )
        assert resp.status_code == 201, resp.text

    return await time_async(
        "upload_single",
        _one,
        iterations=config.iterations,
        warmup=config.warmup,
        throughput_count=config.upload_batch_size,
        throughput_unit="events/s",
    )


# ---------------------------------------------------------------------------
# 2. Upload endpoint — p50/p95/p99 across iterations
# ---------------------------------------------------------------------------
async def bench_upload_latency(
    client: AsyncClient, org_id: uuid.UUID, token: str, config: BenchConfig
) -> BenchStats:
    # Same as bench_upload_single but emphasises latency distribution.
    # We keep them separate so docs can reference either metric clearly.
    return await bench_upload_single(client, org_id, token, config)


# ---------------------------------------------------------------------------
# 3. Collector batch endpoint — 100 events per request
# ---------------------------------------------------------------------------
async def bench_collector_batch(
    client: AsyncClient, seeded: SeededOrg, config: BenchConfig
) -> BenchStats:
    async def _one() -> None:
        payload = _batch_payload(config.batch_size)
        resp = await client.post(
            "/api/v1/ingest/batch",
            headers={"X-Collector-Key": seeded.collector_key},
            json=payload,
        )
        assert resp.status_code == 202, resp.text

    return await time_async(
        "collector_batch",
        _one,
        iterations=config.iterations,
        warmup=config.warmup,
        throughput_count=config.batch_size,
        throughput_unit="events/s",
    )


# ---------------------------------------------------------------------------
# 4. Detection worker — process_pending on a batch of unprocessed events
# ---------------------------------------------------------------------------
async def bench_detection_worker(
    db: AsyncSession, seeded: SeededOrg, config: BenchConfig
) -> BenchStats:
    """Seed ``upload_batch_size`` pending events, then measure process_pending.

    Between iterations, we mark the processed events back to pending so
    each iteration works on the same volume. This measures throughput,
    not dedup or accumulation.

    ``process_pending`` defaults to a limit of 100 — we call it
    ``upload_batch_size // 100`` times per iteration.
    """
    from datetime import datetime, timezone

    # Seed: mark N existing events as unprocessed
    pending_ids = (
        await db.execute(
            select(SecurityEvent.id)
            .where(SecurityEvent.organization_id == seeded.org_id)
            .limit(config.upload_batch_size)
        )
    ).scalars().all()

    if not pending_ids:
        raise RuntimeError("detection_worker bench: no events to process")

    async def _one() -> None:
        # Mark them unprocessed for this iteration
        for eid in pending_ids:
            ev = await db.get(SecurityEvent, eid)
            if ev:
                ev.processed_at = None
        await db.commit()

        # Run worker batches until all pending are processed
        remaining = len(pending_ids)
        while remaining > 0:
            n = await detection_service.process_pending(db, limit=100)
            if n == 0:
                break
            remaining -= n

    return await time_async(
        "detection_worker",
        _one,
        iterations=config.iterations,
        warmup=config.warmup,
        throughput_count=len(pending_ids),
        throughput_unit="events/s",
    )


# ---------------------------------------------------------------------------
# 5. Event list — baseline (no filters)
# ---------------------------------------------------------------------------
async def bench_event_list(
    client: AsyncClient, org_id: uuid.UUID, token: str, config: BenchConfig
) -> BenchStats:
    async def _one() -> None:
        resp = await client.get(
            f"/api/v1/organizations/{org_id}/events",
            headers=_auth(token),
            params={"limit": 50, "offset": 0},
        )
        assert resp.status_code == 200, resp.text

    return await time_async(
        "events_list",
        _one,
        iterations=config.iterations,
        warmup=config.warmup,
    )


# ---------------------------------------------------------------------------
# 6. Event list — filtered by source_ip
# ---------------------------------------------------------------------------
async def bench_event_list_filtered_ip(
    client: AsyncClient, org_id: uuid.UUID, token: str, config: BenchConfig
) -> BenchStats:
    async def _one() -> None:
        resp = await client.get(
            f"/api/v1/organizations/{org_id}/events",
            headers=_auth(token),
            params={"limit": 50, "offset": 0, "source_ip": "198.51.100.42"},
        )
        assert resp.status_code == 200, resp.text

    return await time_async(
        "events_list_filter_ip",
        _one,
        iterations=config.iterations,
        warmup=config.warmup,
    )


# ---------------------------------------------------------------------------
# 7. Alerts list — filtered by severity
# ---------------------------------------------------------------------------
async def bench_alerts_list(
    client: AsyncClient, org_id: uuid.UUID, token: str, config: BenchConfig
) -> BenchStats:
    async def _one() -> None:
        resp = await client.get(
            f"/api/v1/organizations/{org_id}/alerts",
            headers=_auth(token),
            params={"limit": 50, "offset": 0, "severity": "high"},
        )
        assert resp.status_code == 200, resp.text

    return await time_async(
        "alerts_list_filter",
        _one,
        iterations=config.iterations,
        warmup=config.warmup,
    )


# ---------------------------------------------------------------------------
# 8. Dashboard — aggregated metrics
# ---------------------------------------------------------------------------
async def bench_dashboard(
    client: AsyncClient, org_id: uuid.UUID, token: str, config: BenchConfig
) -> BenchStats:
    async def _one() -> None:
        resp = await client.get(
            f"/api/v1/organizations/{org_id}/dashboard", headers=_auth(token)
        )
        assert resp.status_code == 200, resp.text

    return await time_async(
        "dashboard",
        _one,
        iterations=config.iterations,
        warmup=config.warmup,
    )


# ---------------------------------------------------------------------------
# 9. Concurrent ingestion — N simultaneous batch requests
# ---------------------------------------------------------------------------
async def bench_concurrent_ingest(
    client: AsyncClient, seeded: SeededOrg, config: BenchConfig
) -> BenchStats:
    async def _one() -> None:
        async def _single() -> int:
            payload = _batch_payload(config.batch_size)
            resp = await client.post(
                "/api/v1/ingest/batch",
                headers={"X-Collector-Key": seeded.collector_key},
                json=payload,
            )
            return resp.status_code

        statuses = await asyncio.gather(
            *[_single() for _ in range(config.concurrent)]
        )
        for s in statuses:
            assert s == 202, f"concurrent batch failed with {s}"

    return await time_async(
        "concurrent_ingest",
        _one,
        iterations=max(3, config.iterations // 2),  # fewer iterations (expensive)
        warmup=1,
        throughput_count=config.concurrent * config.batch_size,
        throughput_unit="events/s",
    )