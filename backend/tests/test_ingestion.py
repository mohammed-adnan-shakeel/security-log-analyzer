import io
import json

import pytest
from httpx import AsyncClient

PW = "very-secure-password-123"


async def _setup_org(client: AsyncClient) -> tuple[str, str]:
    """Return (access_token, org_id)."""
    await client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": PW, "full_name": "Alice"},
    )
    login = (
        await client.post(
            "/api/v1/auth/login", json={"email": "alice@example.com", "password": PW}
        )
    ).json()
    token = login["access_token"]
    org = (
        await client.post(
            "/api/v1/organizations",
            json={"name": "Acme"},
            headers={"Authorization": f"Bearer {token}"},
        )
    ).json()
    return token, org["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


SAMPLE_AUTH_LOG = (
    b"Nov 29 10:30:00 srv-01 sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1000 ssh2\n"
    b"Nov 29 10:30:01 srv-01 sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1001 ssh2\n"
    b"Nov 29 10:30:05 srv-01 sshd[1]: Accepted password for admin "
    b"from 192.0.2.15 port 1002 ssh2\n"
    b"Nov 29 10:30:15 srv-01 sudo: admin : TTY=pts/0 ; PWD=/root ; "
    b"USER=root ; COMMAND=/bin/bash\n"
)


@pytest.mark.asyncio
async def test_upload_linux_auth_creates_events(client: AsyncClient):
    token, org_id = await _setup_org(client)

    resp = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("auth.log", SAMPLE_AUTH_LOG, "text/plain")},
        data={"format": "linux_auth", "source_hostname": "srv-01"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["batch"]["accepted_count"] == 4
    assert body["batch"]["rejected_count"] == 0
    assert body["batch"]["status"] == "completed"
    assert body["batch"]["resolved_format"] == "linux_auth"

    listing = await client.get(
        f"/api/v1/organizations/{org_id}/events", headers=_auth(token)
    )
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert listing.json()["total"] == 4
    types = {ev["event_type"] for ev in items}
    assert "authentication_failure" in types
    assert "authentication_success" in types
    assert "privilege_change" in types


@pytest.mark.asyncio
async def test_reupload_same_file_dedupes(client: AsyncClient):
    token, org_id = await _setup_org(client)
    files = {"file": ("auth.log", SAMPLE_AUTH_LOG, "text/plain")}
    data = {"format": "linux_auth", "source_hostname": "srv-01"}

    first = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token), files=files, data=data,
    )
    assert first.json()["batch"]["accepted_count"] == 4

    second = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("auth.log", SAMPLE_AUTH_LOG, "text/plain")},
        data=data,
    )
    # All events deduplicated
    assert second.json()["batch"]["accepted_count"] == 0
    assert second.json()["batch"]["rejected_count"] == 4

    listing = await client.get(
        f"/api/v1/organizations/{org_id}/events", headers=_auth(token)
    )
    assert listing.json()["total"] == 4  # not 8


@pytest.mark.asyncio
async def test_upload_json_dedup_within_file(client: AsyncClient):
    token, org_id = await _setup_org(client)
    ev = {
        "timestamp": "2026-11-29T10:30:00Z",
        "event_type": "authentication_failure",
        "username": "admin",
        "source_ip": "192.0.2.15",
        "message": "bad",
    }
    payload = json.dumps([ev, ev]).encode()
    resp = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("events.json", payload, "application/json")},
        data={"format": "auto"},
    )
    body = resp.json()
    assert body["batch"]["accepted_count"] == 1
    assert body["batch"]["rejected_count"] == 1


@pytest.mark.asyncio
async def test_upload_rejects_oversized_file(client: AsyncClient):
    token, org_id = await _setup_org(client)
    big = b"x" * (11 * 1024 * 1024)
    resp = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("auth.log", big, "text/plain")},
    )
    assert resp.status_code == 413


@pytest.mark.asyncio
async def test_upload_requires_auth(client: AsyncClient):
    token, org_id = await _setup_org(client)
    resp = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        files={"file": ("auth.log", SAMPLE_AUTH_LOG, "text/plain")},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_upload_rejects_other_tenant(client: AsyncClient):
    token_a, org_a = await _setup_org(client)

    # Second user creates their own org
    await client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "password": PW, "full_name": "Bob"},
    )
    login_b = (
        await client.post(
            "/api/v1/auth/login", json={"email": "bob@example.com", "password": PW}
        )
    ).json()
    token_b = login_b["access_token"]

    resp = await client.post(
        f"/api/v1/ingest/organizations/{org_a}/upload",
        headers=_auth(token_b),
        files={"file": ("auth.log", SAMPLE_AUTH_LOG, "text/plain")},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_event_detail_cross_tenant_404(client: AsyncClient):
    token_a, org_a = await _setup_org(client)
    await client.post(
        f"/api/v1/ingest/organizations/{org_a}/upload",
        headers=_auth(token_a),
        files={"file": ("auth.log", SAMPLE_AUTH_LOG, "text/plain")},
        data={"source_hostname": "srv-01"},
    )
    events = (
        await client.get(
            f"/api/v1/organizations/{org_a}/events", headers=_auth(token_a)
        )
    ).json()["items"]
    event_id = events[0]["id"]

    # Bob tries to read Alice's event
    await client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "password": PW, "full_name": "Bob"},
    )
    login_b = (
        await client.post(
            "/api/v1/auth/login", json={"email": "bob@example.com", "password": PW}
        )
    ).json()
    resp = await client.get(
        f"/api/v1/organizations/{org_a}/events/{event_id}",
        headers=_auth(login_b["access_token"]),
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_batches_list_returns_recent(client: AsyncClient):
    token, org_id = await _setup_org(client)
    await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("auth.log", SAMPLE_AUTH_LOG, "text/plain")},
    )
    resp = await client.get(
        f"/api/v1/ingest/organizations/{org_id}/batches", headers=_auth(token)
    )
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["status"] == "completed"