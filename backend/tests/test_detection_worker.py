"""Integration: upload log → run worker → assert alerts + evidence."""
import pytest
from httpx import AsyncClient

from app.services import detection_service

PW = "very-secure-password-123"

BRUTE_LOG = (
    b"Nov 30 10:00:00 srv-01 sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1000 ssh2\n"
    b"Nov 30 10:00:01 srv-01 sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1001 ssh2\n"
    b"Nov 30 10:00:02 srv-01 sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1002 ssh2\n"
    b"Nov 30 10:00:03 srv-01 sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1003 ssh2\n"
    b"Nov 30 10:00:04 srv-01 sshd[1]: Failed password for admin "
    b"from 192.0.2.15 port 1004 ssh2\n"
    b"Nov 30 10:00:06 srv-01 sshd[1]: Accepted password for admin "
    b"from 192.0.2.15 port 1005 ssh2\n"
)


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
async def test_worker_creates_brute_force_and_suspicious_login(
    client: AsyncClient, db_session
):
    token, org_id = await _setup(client)
    await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("auth.log", BRUTE_LOG, "text/plain")},
        data={"format": "linux_auth", "source_hostname": "srv-01"},
    )

    # Run one worker batch manually
    processed = await detection_service.process_pending(db_session)
    assert processed == 6

    alerts = await client.get(
        f"/api/v1/organizations/{org_id}/alerts", headers=_auth(token)
    )
    assert alerts.status_code == 200
    items = alerts.json()["items"]
    codes = {a["rule_code"] for a in items}
    assert "SSH_BRUTE_FORCE" in codes
    assert "LOGIN_AFTER_FAILURE" in codes

    # Every alert must have evidence
    for a in items:
        assert a["event_count"] >= 1


@pytest.mark.asyncio
async def test_worker_marks_events_processed(client: AsyncClient, db_session):
    from sqlalchemy import func, select
    from app.models.security_event import SecurityEvent

    token, org_id = await _setup(client)
    await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("auth.log", BRUTE_LOG, "text/plain")},
        data={"format": "linux_auth"},
    )
    await detection_service.process_pending(db_session)

    pending = await db_session.scalar(
        select(func.count()).select_from(SecurityEvent).where(
            SecurityEvent.processed_at.is_(None)
        )
    )
    assert pending == 0


@pytest.mark.asyncio
async def test_worker_is_idempotent(client: AsyncClient, db_session):
    token, org_id = await _setup(client)
    await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("auth.log", BRUTE_LOG, "text/plain")},
        data={"format": "linux_auth"},
    )
    await detection_service.process_pending(db_session)
    first_count = len(
        (
            await client.get(
                f"/api/v1/organizations/{org_id}/alerts", headers=_auth(token)
            )
        ).json()["items"]
    )

    # Second run has no pending events → no new alerts
    processed = await detection_service.process_pending(db_session)
    assert processed == 0

    second_count = len(
        (
            await client.get(
                f"/api/v1/organizations/{org_id}/alerts", headers=_auth(token)
            )
        ).json()["items"]
    )
    assert second_count == first_count