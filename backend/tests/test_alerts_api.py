import pytest
from httpx import AsyncClient

from app.services import detection_service

PW = "very-secure-password-123"

LOG = (
    b"Nov 30 10:00:00 srv sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1000 ssh2\n"
    b"Nov 30 10:00:01 srv sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1001 ssh2\n"
    b"Nov 30 10:00:02 srv sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1002 ssh2\n"
    b"Nov 30 10:00:03 srv sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1003 ssh2\n"
    b"Nov 30 10:00:04 srv sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1004 ssh2\n"
)


async def _setup_and_detect(client: AsyncClient, db_session) -> tuple[str, str]:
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
    org_id = org["id"]
    await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("auth.log", LOG, "text/plain")},
        data={"format": "linux_auth", "source_hostname": "srv"},
    )
    await detection_service.process_pending(db_session)
    return token, org_id


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_list_and_get_alert(client: AsyncClient, db_session):
    token, org_id = await _setup_and_detect(client, db_session)
    listing = await client.get(
        f"/api/v1/organizations/{org_id}/alerts", headers=_auth(token)
    )
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert len(items) >= 1
    alert_id = items[0]["id"]

    detail = await client.get(
        f"/api/v1/organizations/{org_id}/alerts/{alert_id}", headers=_auth(token)
    )
    assert detail.status_code == 200
    assert detail.json()["id"] == alert_id


@pytest.mark.asyncio
async def test_filter_alerts_by_severity(client: AsyncClient, db_session):
    token, org_id = await _setup_and_detect(client, db_session)
    resp = await client.get(
        f"/api/v1/organizations/{org_id}/alerts?severity=high",
        headers=_auth(token),
    )
    assert resp.status_code == 200
    for a in resp.json()["items"]:
        assert a["severity"] == "high"


@pytest.mark.asyncio
async def test_update_alert_status(client: AsyncClient, db_session):
    token, org_id = await _setup_and_detect(client, db_session)
    alert_id = (
        await client.get(
            f"/api/v1/organizations/{org_id}/alerts", headers=_auth(token)
        )
    ).json()["items"][0]["id"]

    resp = await client.patch(
        f"/api/v1/organizations/{org_id}/alerts/{alert_id}",
        headers=_auth(token),
        json={"status": "acknowledged"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "acknowledged"


@pytest.mark.asyncio
async def test_invalid_status_rejected(client: AsyncClient, db_session):
    token, org_id = await _setup_and_detect(client, db_session)
    alert_id = (
        await client.get(
            f"/api/v1/organizations/{org_id}/alerts", headers=_auth(token)
        )
    ).json()["items"][0]["id"]

    resp = await client.patch(
        f"/api/v1/organizations/{org_id}/alerts/{alert_id}",
        headers=_auth(token),
        json={"status": "made_up_status"},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_timeline_returns_evidence(client: AsyncClient, db_session):
    token, org_id = await _setup_and_detect(client, db_session)
    alert_id = (
        await client.get(
            f"/api/v1/organizations/{org_id}/alerts", headers=_auth(token)
        )
    ).json()["items"][0]["id"]

    resp = await client.get(
        f"/api/v1/organizations/{org_id}/alerts/{alert_id}/timeline",
        headers=_auth(token),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) >= 1
    # Timeline must be chronological
    timestamps = [item["event"]["event_timestamp"] for item in body["items"]]
    assert timestamps == sorted(timestamps)


@pytest.mark.asyncio
async def test_cross_tenant_alert_404(client: AsyncClient, db_session):
    token_a, org_a = await _setup_and_detect(client, db_session)
    alert_id = (
        await client.get(
            f"/api/v1/organizations/{org_a}/alerts", headers=_auth(token_a)
        )
    ).json()["items"][0]["id"]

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
        f"/api/v1/organizations/{org_a}/alerts/{alert_id}", headers=_auth(token_b)
    )
    assert resp.status_code == 404