import pytest
from httpx import AsyncClient

PW = "very-secure-password-123"

SAMPLE_LINES = [
    "Nov 29 10:30:00 srv-01 sshd[1]: Failed password for admin from 192.0.2.15 port 1000 ssh2",
    "Nov 29 10:30:01 srv-01 sshd[1]: Failed password for admin from 192.0.2.15 port 1001 ssh2",
    "Nov 29 10:30:05 srv-01 sshd[1]: Accepted password for admin from 192.0.2.15 port 1002 ssh2",
]


async def _setup_source(client: AsyncClient) -> tuple[str, str, str, str]:
    """Return (user_token, org_id, source_id, collector_key)."""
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
    created = (
        await client.post(
            f"/api/v1/organizations/{org['id']}/sources",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": "srv-01", "hostname": "srv-01"},
        )
    ).json()
    return (
        token,
        org["id"],
        created["source"]["id"],
        created["initial_credential"]["key"],
    )


def _batch(uid: str, lines: list[str]) -> dict:
    return {
        "batch_uid": uid,
        "events": [
            {"format": "linux_auth", "raw_line": line, "file_hint": "/var/log/auth.log"}
            for line in lines
        ],
    }


@pytest.mark.asyncio
async def test_collector_batch_creates_events(client: AsyncClient):
    token, org_id, source_id, key = await _setup_source(client)

    resp = await client.post(
        "/api/v1/ingest/batch",
        headers={"X-Collector-Key": key},
        json=_batch("batch-0001", SAMPLE_LINES),
    )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["batch"]["accepted_count"] == 3
    assert body["batch"]["status"] == "completed"

    listing = await client.get(
        f"/api/v1/organizations/{org_id}/events",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert listing.json()["total"] == 3

    source = await client.get(
        f"/api/v1/organizations/{org_id}/sources/{source_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert source.json()["last_event_at"] is not None


@pytest.mark.asyncio
async def test_collector_batch_idempotent_on_same_uid(client: AsyncClient):
    _, org_id, _, key = await _setup_source(client)
    payload = _batch("batch-0001", SAMPLE_LINES)

    first = await client.post(
        "/api/v1/ingest/batch",
        headers={"X-Collector-Key": key},
        json=payload,
    )
    second = await client.post(
        "/api/v1/ingest/batch",
        headers={"X-Collector-Key": key},
        json=payload,
    )
    # Same UID → cached result, not a new ingestion attempt
    assert first.json()["batch"]["accepted_count"] == 3
    assert second.json()["batch"]["accepted_count"] == 3
    assert first.json()["batch"]["id"] == second.json()["batch"]["id"]


@pytest.mark.asyncio
async def test_collector_batch_different_uid_same_lines_dedupes(client: AsyncClient):
    _, org_id, _, key = await _setup_source(client)

    await client.post(
        "/api/v1/ingest/batch",
        headers={"X-Collector-Key": key},
        json=_batch("batch-0001", SAMPLE_LINES),
    )
    # Different UID, same lines → event_uid dedup catches it
    resp = await client.post(
        "/api/v1/ingest/batch",
        headers={"X-Collector-Key": key},
        json=_batch("batch-0002", SAMPLE_LINES),
    )
    assert resp.json()["batch"]["accepted_count"] == 0
    assert resp.json()["batch"]["rejected_count"] == 3


@pytest.mark.asyncio
async def test_collector_batch_bad_key_401(client: AsyncClient):
    await _setup_source(client)
    resp = await client.post(
        "/api/v1/ingest/batch",
        headers={"X-Collector-Key": "sla_bogus"},
        json=_batch("batch-0001", SAMPLE_LINES),
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_collector_batch_rejects_unsupported_format(client: AsyncClient):
    _, _, _, key = await _setup_source(client)
    payload = {
        "batch_uid": "batch-0001",
        "events": [{"format": "windows_evtx", "raw_line": "irrelevant"}],
    }
    resp = await client.post(
        "/api/v1/ingest/batch",
        headers={"X-Collector-Key": key},
        json=payload,
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_revoked_key_cannot_submit(client: AsyncClient):
    token, org_id, source_id, key = await _setup_source(client)

    await client.delete(
        f"/api/v1/organizations/{org_id}/sources/{source_id}/credentials",
        headers={"Authorization": f"Bearer {token}"},
    )
    # Note: no credential_id → 404; use rotate to invalidate instead.
    # Simpler: rotate, then use the old key.
    rotated = (
        await client.post(
            f"/api/v1/organizations/{org_id}/sources/{source_id}/credentials",
            headers={"Authorization": f"Bearer {token}"},
        )
    ).json()
    assert rotated["key"] != key

    resp = await client.post(
        "/api/v1/ingest/batch",
        headers={"X-Collector-Key": key},
        json=_batch("batch-0001", SAMPLE_LINES),
    )
    assert resp.status_code == 401