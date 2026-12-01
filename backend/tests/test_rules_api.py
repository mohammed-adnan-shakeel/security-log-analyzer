import pytest
from httpx import AsyncClient

PW = "very-secure-password-123"


async def _setup(client: AsyncClient) -> tuple[str, str]:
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
async def test_org_creation_seeds_four_rules(client: AsyncClient):
    token, org_id = await _setup(client)
    resp = await client.get(
        f"/api/v1/organizations/{org_id}/rules", headers=_auth(token)
    )
    assert resp.status_code == 200
    rules = resp.json()
    assert len(rules) == 4
    codes = {r["rule_code"] for r in rules}
    assert codes == {
        "SSH_BRUTE_FORCE",
        "PASSWORD_SPRAY",
        "LOGIN_AFTER_FAILURE",
        "PRIVILEGE_CHANGE",
    }


@pytest.mark.asyncio
async def test_update_rule_threshold(client: AsyncClient):
    token, org_id = await _setup(client)
    rules = (
        await client.get(
            f"/api/v1/organizations/{org_id}/rules", headers=_auth(token)
        )
    ).json()
    brute = next(r for r in rules if r["rule_code"] == "SSH_BRUTE_FORCE")
    rule_id = brute["id"]

    resp = await client.patch(
        f"/api/v1/organizations/{org_id}/rules/{rule_id}",
        headers=_auth(token),
        json={"threshold": 10, "enabled": False},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["threshold"] == 10
    assert body["enabled"] is False


@pytest.mark.asyncio
async def test_update_rule_invalid_severity_rejected(client: AsyncClient):
    token, org_id = await _setup(client)
    rules = (
        await client.get(
            f"/api/v1/organizations/{org_id}/rules", headers=_auth(token)
        )
    ).json()
    rule_id = rules[0]["id"]

    resp = await client.patch(
        f"/api/v1/organizations/{org_id}/rules/{rule_id}",
        headers=_auth(token),
        json={"severity": "apocalyptic"},  # not in enum
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_cross_tenant_rule_404(client: AsyncClient):
    token_a, org_a = await _setup(client)
    rules_a = (
        await client.get(
            f"/api/v1/organizations/{org_a}/rules", headers=_auth(token_a)
        )
    ).json()
    rule_id = rules_a[0]["id"]

    await client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "password": PW, "full_name": "Bob"},
    )
    token_b = (
        await client.post(
            "/api/v1/auth/login", json={"email": "bob@example.com", "password": PW}
        )
    ).json()["access_token"]

    resp = await client.get(
        f"/api/v1/organizations/{org_a}/rules/{rule_id}", headers=_auth(token_b)
    )
    assert resp.status_code == 404