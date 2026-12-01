import pytest
from httpx import AsyncClient

PW = "very-secure-password-123"

# Mixed-severity log: one failure (low), one success (info), one sudo (medium).
LOG = (
    b"Nov 30 10:00:00 srv sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1000 ssh2\n"
    b"Nov 30 10:00:01 srv sshd[1]: Accepted password for admin "
    b"from 192.0.2.15 port 1001 ssh2\n"
    b"Nov 30 10:00:02 srv sudo: alice : TTY=pts/0 ; PWD=/home/alice ; "
    b"USER=root ; COMMAND=/bin/bash\n"
)


async def _setup(client: AsyncClient) -> tuple[str, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": PW, "full_name": "Alice"},
    )
    login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": PW},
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
    await client.post(
        f"/api/v1/ingest/organizations/{org['id']}/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("auth.log", LOG, "text/plain")},
        data={"format": "linux_auth", "source_hostname": "srv"},
    )
    return token, org["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_events_severity_filter(client: AsyncClient):
    token, org_id = await _setup(client)

    all_resp = await client.get(
        f"/api/v1/organizations/{org_id}/events", headers=_auth(token)
    )
    assert all_resp.status_code == 200
    assert all_resp.json()["total"] == 3

    low_resp = await client.get(
        f"/api/v1/organizations/{org_id}/events?severity=low",
        headers=_auth(token),
    )
    assert low_resp.status_code == 200
    low_items = low_resp.json()["items"]
    assert len(low_items) >= 1
    for ev in low_items:
        assert ev["severity"] == "low"

    info_resp = await client.get(
        f"/api/v1/organizations/{org_id}/events?severity=info",
        headers=_auth(token),
    )
    info_items = info_resp.json()["items"]
    assert len(info_items) >= 1
    for ev in info_items:
        assert ev["severity"] == "info"

    medium_resp = await client.get(
        f"/api/v1/organizations/{org_id}/events?severity=medium",
        headers=_auth(token),
    )
    medium_items = medium_resp.json()["items"]
    assert len(medium_items) >= 1
    for ev in medium_items:
        assert ev["severity"] == "medium"


@pytest.mark.asyncio
async def test_events_invalid_severity_422(client: AsyncClient):
    token, org_id = await _setup(client)
    resp = await client.get(
        f"/api/v1/organizations/{org_id}/events?severity=apocalyptic",
        headers=_auth(token),
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_events_severity_combined_with_type(client: AsyncClient):
    token, org_id = await _setup(client)
    resp = await client.get(
        f"/api/v1/organizations/{org_id}/events"
        f"?severity=low&event_type=authentication_failure",
        headers=_auth(token),
    )
    assert resp.status_code == 200
    for ev in resp.json()["items"]:
        assert ev["severity"] == "low"
        assert ev["event_type"] == "authentication_failure"