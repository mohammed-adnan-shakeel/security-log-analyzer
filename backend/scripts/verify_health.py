"""Verify a deployed Security Log Analyzer instance's health.

Usage:
    python scripts/verify_health.py --api-url http://localhost:8000
    python scripts/verify_health.py --api-url https://sla.example.com --json

Exit codes:
    0   all checks pass
    1   one or more checks fail (API up, dependency down)
    2   cannot reach the API at all
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass

import httpx


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str
    latency_ms: float


@dataclass
class HealthReport:
    api_url: str
    overall_ok: bool
    checks: list[CheckResult]


def _get(client: httpx.Client, url: str, name: str) -> CheckResult:
    import time

    start = time.perf_counter()
    try:
        resp = client.get(url, timeout=5.0)
        elapsed = (time.perf_counter() - start) * 1000.0
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code != 200:
            return CheckResult(
                name=name,
                ok=False,
                detail=f"HTTP {resp.status_code}: {resp.text[:120]}",
                latency_ms=elapsed,
            )
        ok = body.get("status") in {"ok", "ready"}
        return CheckResult(
            name=name,
            ok=ok,
            detail=str(body),
            latency_ms=elapsed,
        )
    except httpx.HTTPError as exc:
        elapsed = (time.perf_counter() - start) * 1000.0
        return CheckResult(
            name=name,
            ok=False,
            detail=f"{type(exc).__name__}: {exc}",
            latency_ms=elapsed,
        )


def check_health(api_url: str) -> HealthReport:
    base = api_url.rstrip("/")
    with httpx.Client() as client:
        liveness = _get(client, f"{base}/api/v1/health", "liveness")
        readiness = _get(client, f"{base}/api/v1/health/ready", "readiness")
    return HealthReport(
        api_url=api_url,
        overall_ok=liveness.ok and readiness.ok,
        checks=[liveness, readiness],
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="verify_health")
    p.add_argument("--api-url", required=True)
    p.add_argument("--json", action="store_true", help="JSON output")
    args = p.parse_args(argv)

    report = check_health(args.api_url)

    if args.json:
        print(json.dumps(asdict(report), indent=2))
    else:
        print(f"API: {report.api_url}")
        for c in report.checks:
            mark = "PASS" if c.ok else "FAIL"
            print(f"  [{mark}] {c.name} ({c.latency_ms:.1f} ms) — {c.detail}")
        print(f"Overall: {'HEALTHY' if report.overall_ok else 'DEGRADED'}")

    if not any(c.name == "liveness" and c.ok for c in report.checks):
        # Cannot reach API at all — distinct exit code so CI/alerting
        # can page differently for "service down" vs "dependency down".
        return 2
    return 0 if report.overall_ok else 1


if __name__ == "__main__":
    sys.exit(main())