"""Reliability acceptance tests — fills §15.2 coverage gaps."""
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.security_event import SecurityEvent
from app.services import detection_service
from tests.acceptance.conftest import PW_ADMIN


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _admin_org(client: AsyncClient) -> tuple[str, str]:
    email = f"rel-{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW_ADMIN, "full_name": "R"},
    )
    login = (
        await client.post(
            "/api/v1/auth/login", json={"email": email, "password": PW_ADMIN}
        )
    ).json()
    token = login["access_token"]
    org = (
        await client.post(
            "/api/v1/organizations",
            json={"name": f"R-{uuid.uuid4().hex[:8]}"},
            headers=_auth(token),
        )
    ).json()
    return token, org["id"]


# ---------------------------------------------------------------------------
# §15.2.6 — malformed input doesn't crash the app
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_reliability_6_malformed_json(client: AsyncClient):
    """Malformed JSON: response is not 5xx; batch reports rejection."""
    token, org_id = await _admin_org(client)
    resp = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("bad.json", b"{not valid json}", "application/json")},
        data={"format": "json"},
    )
    assert resp.status_code < 500
    body = resp.json()
    assert body["batch"]["accepted_count"] == 0
    assert body["batch"]["status"] in ("failed", "partial")
    assert len(body["error_sample"]) >= 1


@pytest.mark.asyncio
async def test_reliability_6_bad_encoding_400(client: AsyncClient):
    """Binary garbage with format=json → 400, not 5xx."""
    token, org_id = await _admin_org(client)
    resp = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={
            "file": ("bad.json", b"\xff\xfe\x00\x00\x00", "application/json"),
        },
        data={"format": "json"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_reliability_6_empty_file_400(client: AsyncClient):
    """Empty upload → 400, not a crash."""
    token, org_id = await _admin_org(client)
    resp = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("empty.log", b"", "text/plain")},
        data={"format": "linux_auth"},
    )
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# §15.2.5 — worker restarts recover pending events
#
# The transactional contract: `process_pending` calls `db.commit()` ONCE
# at the end of the batch. If the worker crashes mid-batch (any exception
# propagating out of `evaluate_event`), the transaction rolls back and no
# `processed_at` is set. The next worker run re-fetches the same events
# and processes them again.
#
# This test proves the rollback behavior — the guarantee that makes
# "worker restarts recover pending events" true.
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_reliability_15_worker_crash_keeps_events_pending(
    client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    token, org_id = await _admin_org(client)

    # Create three events
    log = (
        b"Nov 30 10:00:00 srv sshd[1]: Failed password for admin "
        b"from 192.0.2.15 port 1000 ssh2\n"
        b"Nov 30 10:00:01 srv sshd[1]: Failed password for admin "
        b"from 192.0.2.15 port 1001 ssh2\n"
        b"Nov 30 10:00:02 srv sshd[1]: Failed password for admin "
        b"from 192.0.2.15 port 1002 ssh2\n"
    )
    await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("auth.log", log, "text/plain")},
        data={"format": "linux_auth", "source_hostname": "srv"},
    )

    # Sanity: all pending
    pending_before = await db_session.scalar(
        select(func.count())
        .select_from(SecurityEvent)
        .where(SecurityEvent.processed_at.is_(None))
    )
    assert pending_before == 3

    # Monkeypatch to raise on the second event — simulates worker crash
    original = detection_service.evaluate_event
    call_count = {"n": 0}

    async def crashing(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 2:
            raise RuntimeError("simulated worker crash")
        return await original(*args, **kwargs)

    monkeypatch.setattr(detection_service, "evaluate_event", crashing)

    with pytest.raises(RuntimeError, match="simulated worker crash"):
        await detection_service.process_pending(db_session)

    await db_session.rollback()

    # No commit happened → no processed_at set → events remain recoverable
    pending_after = await db_session.scalar(
        select(func.count())
        .select_from(SecurityEvent)
        .where(SecurityEvent.processed_at.is_(None))
    )
    assert pending_after == 3

    # Undo the patch and re-run — events process normally
    monkeypatch.setattr(detection_service, "evaluate_event", original)
    processed = await detection_service.process_pending(db_session)
    assert processed == 3

    pending_final = await db_session.scalar(
        select(func.count())
        .select_from(SecurityEvent)
        .where(SecurityEvent.processed_at.is_(None))
    )
    assert pending_final == 0