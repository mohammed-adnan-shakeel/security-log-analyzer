from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient

from app.services import detection_service

PW = "very-secure-password-123"

def _recent_log() -> bytes:
    now = datetime.now(timezone.utc) - timedelta(minutes=1)

    lines = []
    for i in range(6):
        timestamp = now + timedelta(seconds=i)
        prefix = timestamp.strftime("%b %d %H:%M:%S")

        if i < 5:
            message = (
                f"Failed password for admin from 192.0.2.15 "
                f"port {1000 + i} ssh2"
            )
        else:
            message = (
                f"Accepted password for admin from 192.0.2.15 "
                f"port 1005 ssh2"
            )

        lines.append(f"{prefix} srv sshd[1]: {message}")

    return ("\n".join(lines) + "\n").encode("utf-8")


async def _setup(client: AsyncClient, db_session) -> tuple[str, str]:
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
        files={"file": ("auth.log", _recent_log(), "text/plain")},
        data={"format": "linux_auth", "source_hostname": "srv"},
    )
    await detection_service.process_pending(db_session)
    return token, org["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_dashboard_returns_aggregated_stats(client: AsyncClient, db_session):
    token, org_id = await _setup(client, db_session)
    resp = await client.get(
        f"/api/v1/organizations/{org_id}/dashboard", headers=_auth(token)
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["total_events"] == 6
    assert body["events_last_24h"] == 6
    assert body["total_alerts"] >= 1
    assert body["open_alerts"] >= 1
    assert body["alerts_by_severity"]["high"] >= 1
    assert body["sources_total"] == 0  # no collector source registered
    assert body["sources_online"] == 0
    assert len(body["top_source_ips"]) >= 1
    assert body["top_source_ips"][0]["ip"] == "192.0.2.15"
    assert isinstance(body["event_trend"], list)
    assert len(body["recent_alerts"]) >= 1


@pytest.mark.asyncio
async def test_dashboard_empty_org(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "fresh@example.com", "password": PW, "full_name": "Fresh"},
    )
    login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "fresh@example.com", "password": PW},
        )
    ).json()
    token = login["access_token"]
    org = (
        await client.post(
            "/api/v1/organizations",
            json={"name": "Fresh Org"},
            headers=_auth(token),
        )
    ).json()

    resp = await client.get(
        f"/api/v1/organizations/{org['id']}/dashboard", headers=_auth(token)
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_events"] == 0
    assert body["total_alerts"] == 0
    assert body["open_alerts"] == 0
    assert body["sources_total"] == 0
    assert body["top_source_ips"] == []
    assert body["event_trend"] == []
    assert body["recent_alerts"] == []


@pytest.mark.asyncio
async def test_dashboard_cross_tenant_404(client: AsyncClient, db_session):
    token_a, org_a = await _setup(client, db_session)

    await client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "password": PW, "full_name": "Bob"},
    )
    token_b = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "bob@example.com", "password": PW},
        )
    ).json()["access_token"]

    resp = await client.get(
        f"/api/v1/organizations/{org_a}/dashboard", headers=_auth(token_b)
    )
    assert resp.status_code == 404