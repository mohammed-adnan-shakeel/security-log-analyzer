"""Functional acceptance tests — fills §15.1 coverage gaps.

Each test name encodes the acceptance criterion number (e.g. `_10_` maps to
§15.1.10 "cross-organization data access prevented") so the audit document
and this file stay in sync without a separate index.
"""
import uuid

import pytest
from httpx import AsyncClient

from tests.acceptance.conftest import PW_ADMIN, admin_setup  # noqa: F401


# ---------------------------------------------------------------------------
# §15.1.10 — cross-organization data access prevented
#
# One test per endpoint that lacked cross-tenant coverage. Each uses the
# same shape: two independent orgs, verify org A's resources return 404 to
# org B (not 403 — 403 would leak org existence).
# ---------------------------------------------------------------------------
async def _two_orgs(client: AsyncClient) -> tuple[str, str, str, str]:
    """Create two admin users, each with their own org. Returns
    (token_a, org_a_id, token_b, org_b_id)."""
    async def _one(suffix: str) -> tuple[str, str]:
        email = f"u-{suffix}-{uuid.uuid4().hex[:6]}@example.com"
        await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": PW_ADMIN, "full_name": suffix},
        )
        login = (
            await client.post(
                "/api/v1/auth/login", json={"email": email, "password": PW_ADMIN}
            )
        ).json()
        token = login["access_token"]
        org = (
            await client.post(
                "/api/v1/organizations",
                json={"name": f"O-{suffix}-{uuid.uuid4().hex[:6]}"},
                headers={"Authorization": f"Bearer {token}"},
            )
        ).json()
        return token, org["id"]

    token_a, org_a = await _one("a")
    token_b, org_b = await _one("b")
    return token_a, org_a, token_b, org_b


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_functional_10_cross_tenant_batches_list(client: AsyncClient):
    token_a, org_a, token_b, _ = await _two_orgs(client)
    resp = await client.get(
        f"/api/v1/ingest/organizations/{org_a}/batches", headers=_auth(token_b)
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_functional_10_cross_tenant_credentials_list(client: AsyncClient):
    token_a, org_a, token_b, _ = await _two_orgs(client)
    # Create a source under org A
    source = (
        await client.post(
            f"/api/v1/organizations/{org_a}/sources",
            headers=_auth(token_a),
            json={"name": "srv-a"},
        )
    ).json()
    resp = await client.get(
        f"/api/v1/organizations/{org_a}/sources/{source['source']['id']}/credentials",
        headers=_auth(token_b),
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_functional_10_cross_tenant_event_detail(client: AsyncClient):
    token_a, org_a, token_b, _ = await _two_orgs(client)
    # Create an event under org A
    log = (
        b"Nov 30 10:00:00 srv sshd[1]: Failed password for admin "
        b"from 192.0.2.15 port 1000 ssh2\n"
    )
    await client.post(
        f"/api/v1/ingest/organizations/{org_a}/upload",
        headers=_auth(token_a),
        files={"file": ("auth.log", log, "text/plain")},
        data={"format": "linux_auth", "source_hostname": "srv"},
    )
    events = (
        await client.get(
            f"/api/v1/organizations/{org_a}/events", headers=_auth(token_a)
        )
    ).json()
    event_id = events["items"][0]["id"]

    resp = await client.get(
        f"/api/v1/organizations/{org_a}/events/{event_id}", headers=_auth(token_b)
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_functional_10_cross_tenant_rule_detail(client: AsyncClient):
    token_a, org_a, token_b, _ = await _two_orgs(client)
    rules = (
        await client.get(
            f"/api/v1/organizations/{org_a}/rules", headers=_auth(token_a)
        )
    ).json()
    rule_id = rules[0]["id"]

    resp = await client.get(
        f"/api/v1/organizations/{org_a}/rules/{rule_id}", headers=_auth(token_b)
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# §15.1.11 — duplicate submissions handled safely
#
# Edge case: retry with the same batch_uid but DIFFERENT payload.
# Documented semantics (see `process_collector_batch`): the cached response
# is returned unconditionally — a well-behaved client retries the same
# payload; a misbehaving client's differing payload is silently ignored,
# which is safe (no double-ingest) and lets the client detect the issue
# from the returned batch metadata.
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_functional_11_same_uid_different_payload_returns_cached(
    client: AsyncClient,
):
    token, org_id = await _single_admin_org(client)
    source = (
        await client.post(
            f"/api/v1/organizations/{org_id}/sources",
            headers=_auth(token),
            json={"name": "srv"},
        )
    ).json()
    source_key = source["initial_credential"]["key"]

    first_payload = {
        "batch_uid": "fixed-batch-uid-0001",
        "events": [
            {
                "format": "linux_auth",
                "raw_line": (
                    "Nov 30 10:00:00 srv sshd[1]: Failed password for admin "
                    "from 192.0.2.15 port 1000 ssh2"
                ),
            },
        ],
    }
    first = await client.post(
        "/api/v1/ingest/batch",
        headers={"X-Collector-Key": source_key},
        json=first_payload,
    )
    first_body = first.json()
    assert first_body["batch"]["accepted_count"] == 1

    # Same batch_uid, completely different event
    different_payload = {
        "batch_uid": "fixed-batch-uid-0001",
        "events": [
            {
                "format": "linux_auth",
                "raw_line": (
                    "Nov 30 11:00:00 srv sshd[1]: Accepted password for bob "
                    "from 192.0.2.99 port 2000 ssh2"
                ),
            },
        ],
    }
    second = await client.post(
        "/api/v1/ingest/batch",
        headers={"X-Collector-Key": source_key},
        json=different_payload,
    )
    second_body = second.json()

    # Cached response — different payload was NOT ingested
    assert second_body["batch"]["id"] == first_body["batch"]["id"]
    assert second_body["batch"]["accepted_count"] == 1

    # Only the first event exists
    listing = await client.get(
        f"/api/v1/organizations/{org_id}/events", headers=_auth(token)
    )
    assert listing.json()["total"] == 1


async def _single_admin_org(client: AsyncClient) -> tuple[str, str]:
    email = f"solo-{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW_ADMIN, "full_name": "Solo"},
    )
    login = (
        await client.post(
            "/api/v1/auth/login", json={"email": email, "password": PW_ADMIN}
        )
    ).json()
    token = login["access_token"]
    org = (
        await client.post(
            "/api/v1/organizations",
            json={"name": f"S-{uuid.uuid4().hex[:8]}"},
            headers=_auth(token),
        )
    ).json()
    return token, org["id"]