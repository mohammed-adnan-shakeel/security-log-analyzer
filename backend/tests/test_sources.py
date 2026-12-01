import pytest
from httpx import AsyncClient

PW = "very-secure-password-123"


async def _setup_org(client: AsyncClient) -> tuple[str, str]:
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


@pytest.mark.asyncio
async def test_create_source_returns_one_time_credential(client: AsyncClient):
    token, org_id = await _setup_org(client)
    resp = await client.post(
        f"/api/v1/organizations/{org_id}/sources",
        headers=_auth(token),
        json={"name": "web-01", "hostname": "web-01", "platform": "linux"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["source"]["name"] == "web-01"
    assert body["source"]["status"] == "never_connected"
    key = body["initial_credential"]["key"]
    assert key.startswith("sla_")
    assert len(key) >= 45
    assert body["initial_credential"]["key_prefix"] == key[:12]


@pytest.mark.asyncio
async def test_create_source_duplicate_name_conflict(client: AsyncClient):
    token, org_id = await _setup_org(client)
    await client.post(
        f"/api/v1/organizations/{org_id}/sources",
        headers=_auth(token),
        json={"name": "web-01"},
    )
    resp = await client.post(
        f"/api/v1/organizations/{org_id}/sources",
        headers=_auth(token),
        json={"name": "web-01"},
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_heartbeat_updates_source_status(client: AsyncClient):
    token, org_id = await _setup_org(client)
    created = (
        await client.post(
            f"/api/v1/organizations/{org_id}/sources",
            headers=_auth(token),
            json={"name": "web-01"},
        )
    ).json()
    key = created["initial_credential"]["key"]
    source_id = created["source"]["id"]

    resp = await client.post(
        "/api/v1/sources/heartbeat",
        headers={"X-Collector-Key": key},
        json={"agent_version": "0.1.0"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    detail = (
        await client.get(
            f"/api/v1/organizations/{org_id}/sources/{source_id}",
            headers=_auth(token),
        )
    ).json()
    assert detail["status"] == "online"
    assert detail["agent_version"] == "0.1.0"
    assert detail["last_heartbeat"] is not None


@pytest.mark.asyncio
async def test_heartbeat_with_bad_key_401(client: AsyncClient):
    resp = await client.post(
        "/api/v1/sources/heartbeat",
        headers={"X-Collector-Key": "sla_not-a-real-key"},
        json={},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_rotate_credential_invalidates_old(client: AsyncClient):
    token, org_id = await _setup_org(client)
    created = (
        await client.post(
            f"/api/v1/organizations/{org_id}/sources",
            headers=_auth(token),
            json={"name": "web-01"},
        )
    ).json()
    old_key = created["initial_credential"]["key"]
    source_id = created["source"]["id"]

    rotated = (
        await client.post(
            f"/api/v1/organizations/{org_id}/sources/{source_id}/credentials",
            headers=_auth(token),
        )
    ).json()
    new_key = rotated["key"]
    assert new_key != old_key

    # Old key rejected
    resp = await client.post(
        "/api/v1/sources/heartbeat",
        headers={"X-Collector-Key": old_key},
        json={},
    )
    assert resp.status_code == 401

    # New key works
    resp = await client.post(
        "/api/v1/sources/heartbeat",
        headers={"X-Collector-Key": new_key},
        json={},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_cross_tenant_cannot_see_source(client: AsyncClient):
    token_a, org_a = await _setup_org(client)
    created = (
        await client.post(
            f"/api/v1/organizations/{org_a}/sources",
            headers=_auth(token_a),
            json={"name": "web-01"},
        )
    ).json()
    source_id = created["source"]["id"]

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

    resp = await client.get(
        f"/api/v1/organizations/{org_a}/sources/{source_id}",
        headers=_auth(token_b),
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_credentials_hides_raw_key(client: AsyncClient):
    token, org_id = await _setup_org(client)
    created = (
        await client.post(
            f"/api/v1/organizations/{org_id}/sources",
            headers=_auth(token),
            json={"name": "web-01"},
        )
    ).json()
    source_id = created["source"]["id"]

    resp = await client.get(
        f"/api/v1/organizations/{org_id}/sources/{source_id}/credentials",
        headers=_auth(token),
    )
    assert resp.status_code == 200
    creds = resp.json()
    assert len(creds) == 1
    assert "key" not in creds[0]
    assert creds[0]["key_prefix"].startswith("sla_")