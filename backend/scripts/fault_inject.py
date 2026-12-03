"""Fault-and-recovery cycle verifier.

Usage:
    python scripts/fault_inject.py \
        --api-url http://localhost:8000 \
        --stop-command "docker compose stop database" \
        --start-command "docker compose start database" \
        --timeout 60

The fault itself is injected via the operator's platform (docker, systemd,
cloud console). This script only *verifies* the application's reaction.

Exit codes:
    0  full cycle passed (ready → not_ready → ready)
    1  pre-fault check failed (app not healthy before the test)
    2  fault did not trigger not_ready within timeout
    3  recovery did not reach ready within timeout
    4  fault command failed
    5  start command failed
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time

import httpx


def _check_ready(api_url: str, timeout_s: float = 5.0) -> bool:
    try:
        resp = httpx.get(
            f"{api_url.rstrip('/')}/api/v1/health/ready", timeout=timeout_s
        )
        if resp.status_code != 200:
            return False
        return resp.json().get("status") == "ready"
    except (httpx.HTTPError, ValueError):
        return False


def _wait_for(
    api_url: str, expected_ready: bool, timeout_s: int, label: str
) -> bool:
    deadline = time.monotonic() + timeout_s
    last_state: bool | None = None
    while time.monotonic() < deadline:
        state = _check_ready(api_url)
        if state != last_state:
            print(
                f"  [{label}] state={state} "
                f"(t+{time.monotonic() - (deadline - timeout_s):.1f}s)",
                flush=True,
            )
            last_state = state
        if state == expected_ready:
            return True
        time.sleep(1.0)
    print(f"  [{label}] TIMEOUT after {timeout_s}s", flush=True)
    return False


def _run(cmd: str, label: str) -> bool:
    print(f"[{label}] {cmd}", flush=True)
    try:
        return subprocess.run(
            cmd, shell=True, check=False, timeout=120
        ).returncode == 0
    except subprocess.TimeoutExpired:
        print(f"  [{label}] TIMEOUT", flush=True)
        return False


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="fault_inject")
    p.add_argument("--api-url", required=True)
    p.add_argument("--stop-command", required=True)
    p.add_argument("--start-command", required=True)
    p.add_argument(
        "--timeout", type=int, default=60, help="Seconds to wait per phase"
    )
    args = p.parse_args(argv)

    # --- Phase 0: pre-flight ----------------------------------------------
    print("[pre-flight] confirming app is healthy before injecting fault")
    if not _wait_for(args.api_url, True, args.timeout, "pre-flight"):
        print("FAIL: app not ready before test", file=sys.stderr)
        return 1

    # --- Phase 1: inject fault --------------------------------------------
    print("[inject] stopping dependency")
    if not _run(args.stop_command, "inject"):
        print("FAIL: stop command failed; attempting recovery", file=sys.stderr)
        _run(args.start_command, "recovery")
        return 4

    print(f"[detect] waiting up to {args.timeout}s for /health/ready → not ready")
    if not _wait_for(args.api_url, False, args.timeout, "detect"):
        print("FAIL: API did not report not_ready", file=sys.stderr)
        _run(args.start_command, "recovery")
        return 2

    # --- Phase 2: recover --------------------------------------------------
    print("[recover] restarting dependency")
    if not _run(args.start_command, "recover"):
        print("FAIL: start command failed", file=sys.stderr)
        return 5

    print(f"[verify] waiting up to {args.timeout}s for /health/ready → ready")
    if not _wait_for(args.api_url, True, args.timeout, "verify"):
        print("FAIL: API did not recover", file=sys.stderr)
        return 3

    print("PASS: full cycle complete (ready → not_ready → ready)")
    return 0


if __name__ == "__main__":
    sys.exit(main())