import pytest
from httpx import AsyncClient

PW_A = "very-secure-password-123"
PW_B = "very-secure-password-456"


async def _token(client: AsyncClient, email: str, password: str) -> str:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": email.split("@")[0]},
    )
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_create_and_list_org(client: AsyncClient):
    token = await _token(client, "alice@example.com", PW_A)

    resp = await client.post(
        "/api/v1/organizations", json={"name": "Acme Corp"}, headers=_auth(token)
    )
    assert resp.status_code == 201, resp.text
    org = resp.json()
    assert org["role"] == "admin"

    resp = await client.get("/api/v1/organizations", headers=_auth(token))
    assert resp.status_code == 200
    orgs = resp.json()
    assert len(orgs) == 1
    assert orgs[0]["name"] == "Acme Corp"
    assert orgs[0]["role"] == "admin"


@pytest.mark.asyncio
async def test_duplicate_org_name_conflict(client: AsyncClient):
    token = await _token(client, "alice@example.com", PW_A)
    await client.post(
        "/api/v1/organizations", json={"name": "Acme"}, headers=_auth(token)
    )
    token_b = await _token(client, "bob@example.com", PW_B)
    resp = await client.post(
        "/api/v1/organizations", json={"name": "Acme"}, headers=_auth(token_b)
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_tenant_isolation_between_orgs(client: AsyncClient):
    token_a = await _token(client, "alice@example.com", PW_A)
    org_a = (
        await client.post(
            "/api/v1/organizations", json={"name": "Alice Org"}, headers=_auth(token_a)
        )
    ).json()

    token_b = await _token(client, "bob@example.com", PW_B)
    org_b = (
        await client.post(
            "/api/v1/organizations", json={"name": "Bob Org"}, headers=_auth(token_b)
        )
    ).json()

    # Alice cannot read Bob's org — 404, not 403 (no existence leak)
    resp = await client.get(
        f"/api/v1/organizations/{org_b['id']}", headers=_auth(token_a)
    )
    assert resp.status_code == 404

    # Bob cannot read Alice's org
    resp = await client.get(
        f"/api/v1/organizations/{org_a['id']}", headers=_auth(token_b)
    )
    assert resp.status_code == 404

    # Alice cannot list Bob's org members either
    resp = await client.get(
        f"/api/v1/organizations/{org_b['id']}/members", headers=_auth(token_a)
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_org_requires_authentication(client: AsyncClient):
    resp = await client.get("/api/v1/organizations")
    assert resp.status_code == 401

    resp = await client.post("/api/v1/organizations", json={"name": "X"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_creator_becomes_admin_member(client: AsyncClient):
    token = await _token(client, "alice@example.com", PW_A)
    org = (
        await client.post(
            "/api/v1/organizations", json={"name": "Acme"}, headers=_auth(token)
        )
    ).json()

    resp = await client.get(
        f"/api/v1/organizations/{org['id']}", headers=_auth(token)
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"

    resp = await client.get(
        f"/api/v1/organizations/{org['id']}/members", headers=_auth(token)
    )
    assert resp.status_code == 200
    members = resp.json()
    assert len(members) == 1
    assert members[0]["role"] == "admin"
    assert members[0]["email"] == "alice@example.com"