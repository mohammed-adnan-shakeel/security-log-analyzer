"""Security acceptance tests — fills §15.3 coverage gaps.

These tests verify *observable behavior* at the storage/endpoint boundary,
not implementation internals. If a future refactor changes Argon2 → some
other hash, `test_security_1_passwords_argon2id_at_rest` fails, forcing
a deliberate decision about the migration.
"""
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.collector_credential import CollectorCredential
from app.models.refresh_token import RefreshToken
from app.models.security_event import SecurityEvent
from app.models.user import User
from tests.acceptance.conftest import (
    PW_ADMIN,
    PW_ANALYST,
    admin_setup,  # noqa: F401
    analyst_setup,  # noqa: F401
)


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# §15.3.1 — no plaintext passwords or collector secrets
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_security_1_passwords_argon2id_at_rest(
    client: AsyncClient, db_session: AsyncSession
):
    email = f"sec-{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW_ADMIN, "full_name": "Sec"},
    )
    user = await db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    assert user.password_hash != PW_ADMIN
    # Argon2id marker (`$argon2id$`) — matches argon2-cffi's output format.
    # If hashing algorithm changes, this test forces an explicit decision.
    assert user.password_hash.startswith("$argon2id$")


@pytest.mark.asyncio
async def test_security_1_refresh_tokens_hashed_at_rest(
    client: AsyncClient, db_session: AsyncSession
):
    import hashlib

    email = f"sec-{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW_ADMIN, "full_name": "Sec"},
    )
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PW_ADMIN}
    )
    raw_refresh = login.json()["refresh_token"]

    rows = await db_session.scalars(select(RefreshToken))
    tokens = list(rows.all())
    assert len(tokens) == 1
    stored = tokens[0]
    # Raw token never stored
    assert stored.token_hash != raw_refresh
    # Hash is deterministic SHA-256 of the raw value
    assert stored.token_hash == hashlib.sha256(raw_refresh.encode()).hexdigest()


@pytest.mark.asyncio
async def test_security_1_collector_keys_hashed_at_rest(
    client: AsyncClient, admin_setup, db_session: AsyncSession
):
    token, org_id = admin_setup
    created = (
        await client.post(
            f"/api/v1/organizations/{org_id}/sources",
            headers=_auth(token),
            json={"name": "sec-srv"},
        )
    ).json()
    raw_key = created["initial_credential"]["key"]

    creds = list((await db_session.scalars(select(CollectorCredential))).all())
    assert len(creds) == 1
    assert creds[0].key_hash != raw_key
    # Prefix preserved for UI identification (intentionally NOT the raw key)
    assert creds[0].key_prefix == raw_key[:12]


# ---------------------------------------------------------------------------
# §15.3.3 — API authorization tested (analyst denied on admin endpoints)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_security_3_analyst_cannot_modify_rules(
    client: AsyncClient, analyst_setup
):
    analyst_token, org_id, _admin_token = analyst_setup

    # Analyst can read rules
    rules = await client.get(
        f"/api/v1/organizations/{org_id}/rules", headers=_auth(analyst_token)
    )
    assert rules.status_code == 200
    rule_id = rules.json()[0]["id"]

    # Analyst cannot PATCH a rule → 403
    resp = await client.patch(
        f"/api/v1/organizations/{org_id}/rules/{rule_id}",
        headers=_auth(analyst_token),
        json={"threshold": 1},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_security_3_analyst_cannot_create_source(
    client: AsyncClient, analyst_setup
):
    analyst_token, org_id, _admin_token = analyst_setup
    resp = await client.post(
        f"/api/v1/organizations/{org_id}/sources",
        headers=_auth(analyst_token),
        json={"name": "sneaky-srv"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# §15.3.4 — uploaded files cannot execute
#
# There is no `eval`/`exec` anywhere in the parser or ingestion path. This
# test verifies that behaviorally: content that would be dangerous if
# interpreted as code is treated strictly as unparseable log data, and
# the application responds normally.
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_security_4_uploaded_payload_treated_as_data(
    client: AsyncClient, admin_setup
):
    token, org_id = admin_setup
    dangerous = (
        b"#!/usr/bin/env python\n"
        b"import os\n"
        b"os.system('echo PWNED')\n"
        b"raise SystemExit('injected')\n"
    )
    resp = await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("evil.log", dangerous, "text/plain")},
        data={"format": "linux_auth"},
    )
    # No 5xx — the payload did not inject an exception into the process
    assert resp.status_code < 500
    # It was treated as unparseable log lines
    body = resp.json()
    assert body["batch"]["accepted_count"] == 0


# ---------------------------------------------------------------------------
# §15.3.6 — sensitive event fields sanitized
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_security_6_password_redacted_from_raw_event(
    client: AsyncClient, admin_setup, db_session: AsyncSession
):
    token, org_id = admin_setup
    log = (
        b"Nov 30 10:00:00 srv myapp[1]: "
        b"login attempt password=hunter2 token=abc123 user=admin\n"
    )
    await client.post(
        f"/api/v1/ingest/organizations/{org_id}/upload",
        headers=_auth(token),
        files={"file": ("app.log", log, "text/plain")},
        data={"format": "linux_auth", "source_hostname": "srv"},
    )

    events = list((await db_session.scalars(select(SecurityEvent))).all())
    assert len(events) == 1
    raw = events[0].raw_event or ""
    assert "hunter2" not in raw, f"password leaked into raw_event: {raw!r}"
    assert "abc123" not in raw, f"token leaked into raw_event: {raw!r}"
    # Redaction marker present
    assert "[REDACTED]" in raw