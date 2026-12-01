"""Run all benchmarks. Example:

    cd backend
    python -m bench --events 100000 --alerts 1000 --reset

Output is a markdown table suitable for pasting into docs/PERFORMANCE.md.
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import settings
from app.core.logging import configure_logging
from app.database.connection import async_session_factory, engine
from app.main import app
from bench.benchmarks import (
    bench_alerts_list,
    bench_collector_batch,
    bench_concurrent_ingest,
    bench_dashboard,
    bench_detection_worker,
    bench_event_list,
    bench_event_list_filtered_ip,
    bench_upload_latency,
    bench_upload_single,
)
from bench.lib import (
    BenchConfig,
    BenchStats,
    print_table,
    reset_schema,
    seed_database,
)

# Silence app logs during bench so numbers aren't drowned out
configure_logging("WARNING")


def _parse_args() -> tuple[BenchConfig, bool, bool]:
    p = argparse.ArgumentParser(
        prog="bench", description="Security Log Analyzer benchmarks"
    )
    p.add_argument("--events", type=int, default=100_000)
    p.add_argument("--alerts", type=int, default=1_000)
    p.add_argument("--sources", type=int, default=50)
    p.add_argument("--batches", type=int, default=500)
    p.add_argument("--iterations", type=int, default=10)
    p.add_argument("--warmup", type=int, default=2)
    p.add_argument("--concurrent", type=int, default=10)
    p.add_argument(
        "--reset",
        action="store_true",
        help="DESTRUCTIVE: drop all tables before seeding",
    )
    p.add_argument(
        "--explain",
        action="store_true",
        help="Print EXPLAIN ANALYZE for the two heaviest queries and exit",
    )
    args = p.parse_args()

    cfg = BenchConfig(
        events=args.events,
        alerts=args.alerts,
        sources=args.sources,
        batches=args.batches,
        iterations=args.iterations,
        warmup=args.warmup,
        concurrent=args.concurrent,
    )
    cfg.validate()
    return cfg, args.reset, args.explain


async def _guard_postgres() -> None:
    """Fail fast if DATABASE_URL isn't Postgres — SQLite perf is meaningless."""
    url = settings.database_url
    if not url.startswith("postgresql"):
        print(
            "ERROR: benchmarks require PostgreSQL.\n"
            "Current DATABASE_URL does not use PostgreSQL.\n"
            "Set a PostgreSQL DATABASE_URL in backend/.env",
            file=sys.stderr,
        )
        sys.exit(2)

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        print(
            f"ERROR: cannot connect to PostgreSQL: {exc}",
            file=sys.stderr,
        )
        sys.exit(3)


async def _explain() -> None:
    """Show query plans for the two heaviest queries.

    EXPLAIN ANALYZE gives the actual plan the planner chose — useful when a
    benchmark regresses and you need to know whether the cause is a missing
    index, a bad plan, or just load.
    """
    async with async_session_factory() as db:
        # Dashboard's heaviest subquery — trend bucketing
        print("\n=== EXPLAIN: dashboard trend bucket ===")
        result = await db.execute(
            text(
                """
                EXPLAIN (ANALYZE, BUFFERS)
                SELECT date_trunc('hour', event_timestamp), COUNT(*)
                FROM security_events
                WHERE organization_id = (
                    SELECT organization_id FROM security_events LIMIT 1
                )
                  AND event_timestamp >= now() - interval '24 hours'
                GROUP BY 1
                ORDER BY 1
                """
            )
        )
        for row in result:
            print(row[0])

        print("\n=== EXPLAIN: events list (no filter) ===")
        result = await db.execute(
            text(
                """
                EXPLAIN (ANALYZE, BUFFERS)
                SELECT * FROM security_events
                WHERE organization_id = (
                    SELECT organization_id FROM security_events LIMIT 1
                )
                ORDER BY event_timestamp DESC
                LIMIT 50 OFFSET 0
                """
            )
        )
        for row in result:
            print(row[0])


async def _run_all(cfg: BenchConfig) -> None:
    # 1. Seed
    print(f"Seeding: {cfg.events:,} events, {cfg.alerts:,} alerts, "
          f"{cfg.sources} sources, {cfg.batches} batches…", file=sys.stderr)
    async with async_session_factory() as db:
        seeded = await seed_database(db, cfg)
    print(f"Seeded org={seeded.org_id}", file=sys.stderr)

    # 2. Benchmarks via ASGI transport
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://bench") as client:
        results: list[BenchStats] = []

        print("Running benchmarks…", file=sys.stderr)
        results.append(
            await bench_upload_single(client, seeded.org_id, seeded.access_token, cfg)
        )
        results.append(
            await bench_upload_latency(client, seeded.org_id, seeded.access_token, cfg)
        )
        results.append(await bench_collector_batch(client, seeded, cfg))

        async with async_session_factory() as db:
            results.append(await bench_detection_worker(db, seeded, cfg))

        results.append(
            await bench_event_list(client, seeded.org_id, seeded.access_token, cfg)
        )
        results.append(
            await bench_event_list_filtered_ip(
                client, seeded.org_id, seeded.access_token, cfg
            )
        )
        results.append(
            await bench_alerts_list(client, seeded.org_id, seeded.access_token, cfg)
        )
        results.append(
            await bench_dashboard(client, seeded.org_id, seeded.access_token, cfg)
        )
        results.append(await bench_concurrent_ingest(client, seeded, cfg))

    # 3. Output
    print_table(results)
    print(
        "Copy the table above into docs/PERFORMANCE.md under the "
        "'Baseline results' section.",
        file=sys.stderr,
    )


async def _main() -> None:
    cfg, do_reset, do_explain = _parse_args()
    await _guard_postgres()

    if do_explain:
        await _explain()
        await engine.dispose()
        return

    if do_reset:
        print(
            "WARNING: --reset will DROP ALL TABLES. Ctrl-C in 5s to abort.",
            file=sys.stderr,
        )
        await asyncio.sleep(5)
        async with async_session_factory() as db:
            await reset_schema(db)
        print("Schema reset complete.", file=sys.stderr)

    await _run_all(cfg)
    await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)