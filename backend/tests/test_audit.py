"""Audit log coverage — verifies §15.3.7 write paths."""
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog

PW = "very-secure-password-123"


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _admin(client: AsyncClient) -> tuple[str, str, str]:
    """Returns (token, org_id, user_id)."""
    email = f"audit-{uuid.uuid4().hex[:8]}@example.com"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW, "full_name": "Audit"},
    )
    user_id = reg.json()["id"]
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PW}
    )
    token = login.json()["access_token"]
    org = (
        await client.post(
            "/api/v1/organizations",
            json={"name": f"Audit-{uuid.uuid4().hex[:8]}"},
            headers=_auth(token),
        )
    ).json()
    return token, org["id"], user_id


async def _last_action(db: AsyncSession, action: str) -> AuditLog | None:
    rows = await db.scalars(
        select(AuditLog)
        .where(AuditLog.action == action)
        .order_by(AuditLog.created_at.desc())
        .limit(1)
    )
    return rows.first()


@pytest.mark.asyncio
async def test_audit_login_success(
    client: AsyncClient, db_session: AsyncSession
):
    await _admin(client)  # performs register + login
    row = await _last_action(db_session, "auth.login")
    assert row is not None
    assert row.user_id is not None
    assert row.ip_address is not None


@pytest.mark.asyncio
async def test_audit_login_failure(
    client: AsyncClient, db_session: AsyncSession
):
    email = f"audit-{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW, "full_name": "Audit"},
    )
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": "wrong-password-12345"}
    )
    assert resp.status_code == 401

    row = await _last_action(db_session, "auth.login_failed")
    assert row is not None
    assert row.user_id is None
    assert row.audit_metadata["email"] == email


@pytest.mark.asyncio
async def test_audit_source_create(
    client: AsyncClient, db_session: AsyncSession
):
    token, org_id, user_id = await _admin(client)
    src = (
        await client.post(
            f"/api/v1/organizations/{org_id}/sources",
            headers=_auth(token),
            json={"name": "audit-src"},
        )
    ).json()

    row = await _last_action(db_session, "source.create")
    assert row is not None
    assert str(row.user_id) == user_id
    assert str(row.organization_id) == org_id
    assert str(row.resource_id) == src["source"]["id"]
    assert row.resource_type == "source"


@pytest.mark.asyncio
async def test_audit_alert_status_change(
    client: AsyncClient, db_session: AsyncSession
):
    # Trigger an alert, then update its status
    token, org_id, user_id = await _admin(client)
    log = (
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
    await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("auth.log", log, "text/plain")},
        data={"format": "linux_auth", "source_hostname": "srv"},
    )
    from app.services import detection_service

    await detection_service.process_pending(db_session)

    alerts = (
        await client.get(
            f"/api/v1/organizations/{org_id}/alerts", headers=_auth(token)
        )
    ).json()
    alert_id = alerts["items"][0]["id"]

    await client.patch(
        f"/api/v1/organizations/{org_id}/alerts/{alert_id}",
        headers=_auth(token),
        json={"status": "acknowledged"},
    )

    row = await _last_action(db_session, "alert.status_update")
    assert row is not None
    assert str(row.resource_id) == alert_id
    assert row.audit_metadata["new_status"] == "acknowledged"
    assert row.audit_metadata["old_status"] == "new"


@pytest.mark.asyncio
async def test_audit_rule_update(
    client: AsyncClient, db_session: AsyncSession
):
    token, org_id, _ = await _admin(client)
    rules = (
        await client.get(
            f"/api/v1/organizations/{org_id}/rules", headers=_auth(token)
        )
    ).json()
    rule_id = rules[0]["id"]

    await client.patch(
        f"/api/v1/organizations/{org_id}/rules/{rule_id}",
        headers=_auth(token),
        json={"threshold": 7},
    )

    row = await _last_action(db_session, "rule.update")
    assert row is not None
    assert row.audit_metadata["changes"] == {"threshold": 7}


@pytest.mark.asyncio
async def test_audit_logout(
    client: AsyncClient, db_session: AsyncSession
):
    email = f"audit-{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW, "full_name": "Audit"},
    )
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PW}
    )
    refresh = login.json()["refresh_token"]
    await client.post("/api/v1/auth/logout", json={"refresh_token": refresh})

    row = await _last_action(db_session, "auth.logout")
    assert row is not None
    assert row.user_id is not None