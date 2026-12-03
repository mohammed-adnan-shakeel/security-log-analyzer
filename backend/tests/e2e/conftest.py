"""E2E test fixtures and helpers.

Tests are **skipped** unless ``--api-url`` is provided. This keeps the
default ``pytest -q`` run fast and green without requiring Docker.

Run via:
    backend/scripts/run_e2e.sh                 # spins up compose + runs
    pytest tests/e2e/ --api-url=http://... -v  # run against existing backend

Every test uses unique emails/org names prefixed with ``e2e-`` so orphaned
rows are trivially identifiable:
    DELETE FROM users WHERE email LIKE 'e2e-%';
"""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Awaitable, Callable

import httpx
import pytest
import pytest_asyncio


# ---------------------------------------------------------------------------
# Command-line option
# ---------------------------------------------------------------------------
def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--api-url",
        action="store",
        default=None,
        help=(
            "Base URL of a running backend. When absent, E2E tests are "
            "skipped. Example: --api-url=http://localhost:58000"
        ),
    )


@pytest.fixture(scope="session")
def api_url(request: pytest.FixtureRequest) -> str:
    url = request.config.getoption("--api-url")
    if not url:
        pytest.skip(
            "E2E tests require --api-url (e.g. --api-url=http://localhost:58000). "
            "Use backend/scripts/run_e2e.sh for the fully automated flow."
        )
    return str(url).rstrip("/")


# ---------------------------------------------------------------------------
# HTTP client
# ---------------------------------------------------------------------------
@pytest_asyncio.fixture
async def client(api_url: str) -> httpx.AsyncClient:
    async with httpx.AsyncClient(base_url=api_url, timeout=30.0) as c:
        # Sanity check — fail fast with a clear message rather than
        # a cryptic ConnectError inside every test.
        try:
            resp = await c.get("/api/v1/health")
        except httpx.HTTPError as exc:
            pytest.fail(
                f"Backend at {api_url} is unreachable: {exc}. "
                "Start it with `backend/scripts/run_e2e.sh` or "
                "`uvicorn app.main:app`."
            )
        if resp.status_code != 200:
            pytest.fail(f"Backend health check returned {resp.status_code}")
        yield c


# ---------------------------------------------------------------------------
# Helpers (module-level, importable by tests)
# ---------------------------------------------------------------------------
def unique_email(prefix: str = "e2e") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def unique_org_name() -> str:
    return f"E2E-{uuid.uuid4().hex[:10]}"


E2E_PASSWORD = "e2e-only-secure-password-123"


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def wait_for(
    predicate: Callable[[], Awaitable[Any]],
    *,
    timeout: float = 20.0,
    interval: float = 0.5,
    description: str = "condition",
) -> Any:
    """Poll ``predicate`` until it returns truthy. Raises on timeout.

    The description lands in the assertion message so a flaky E2E test
    reports *what* it was waiting for, not just "timed out".
    """
    deadline = time.monotonic() + timeout
    last_result: Any = None
    while time.monotonic() < deadline:
        last_result = await predicate()
        if last_result:
            return last_result
        await asyncio.sleep(interval)
    raise AssertionError(
        f"Timeout after {timeout}s waiting for {description} "
        f"(last poll result: {last_result!r})"
    )


async def register_and_login(client: httpx.AsyncClient) -> tuple[str, str]:
    """Register a fresh user, log in, return ``(email, access_token)``."""
    email = unique_email()
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": E2E_PASSWORD, "full_name": "E2E User"},
    )
    assert reg.status_code == 201, reg.text
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": E2E_PASSWORD}
    )
    assert login.status_code == 200, login.text
    return email, login.json()["access_token"]


async def setup_admin_org(
    client: httpx.AsyncClient,
) -> tuple[str, str, str]:
    """Register a fresh user + org. Returns ``(access_token, org_id, user_id)``."""
    email = unique_email("e2e-admin")
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": E2E_PASSWORD, "full_name": "E2E Admin"},
    )
    assert reg.status_code == 201, reg.text
    user_id = reg.json()["id"]

    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": E2E_PASSWORD}
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]

    org = await client.post(
        "/api/v1/organizations",
        json={"name": unique_org_name()},
        headers=auth(token),
    )
    assert org.status_code == 201, org.text
    return token, org.json()["id"], user_id


def bruteforce_log(
    *, source_ip: str = "192.0.2.15", username: str = "admin", failures: int = 5
) -> bytes:
    """Synthetic Linux auth log with N failed logins from one IP."""
    lines = []
    for i in range(failures):
        lines.append(
            f"Nov 30 10:00:{i:02d} e2e-host sshd[1]: Failed password for "
            f"{username} from {source_ip} port {10000 + i} ssh2"
        )
    return ("\n".join(lines) + "\n").encode("utf-8")


async def upload_log(
    client: httpx.AsyncClient,
    token: str,
    org_id: str,
    *,
    content: bytes,
    source_hostname: str,
) -> dict:
    resp = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=auth(token),
        files={"file": ("auth.log", content, "text/plain")},
        data={"format": "linux_auth", "source_hostname": source_hostname},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def count_alerts(
    client: httpx.AsyncClient,
    token: str,
    org_id: str,
    *,
    rule_code: str | None = None,
) -> int:
    params: dict[str, Any] = {"limit": 200}
    if rule_code:
        params["rule_code"] = rule_code
    resp = await client.get(
        f"/api/v1/organizations/{org_id}/alerts",
        headers=auth(token),
        params=params,
    )
    assert resp.status_code == 200, resp.text
    return len(resp.json()["items"])


async def find_rule(
    client: httpx.AsyncClient, token: str, org_id: str, rule_code: str
) -> dict:
    resp = await client.get(
        f"/api/v1/organizations/{org_id}/rules", headers=auth(token)
    )
    assert resp.status_code == 200, resp.text
    for r in resp.json():
        if r["rule_code"] == rule_code:
            return r
    raise AssertionError(f"rule {rule_code!r} not found in {resp.json()}")