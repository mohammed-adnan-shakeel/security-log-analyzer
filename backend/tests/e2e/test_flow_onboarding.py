"""Flow 1: new user → org → source → ingest → detect → investigate.

Covers the primary product workflow from report §2 "Example use case".
"""
import asyncio

import pytest

from tests.e2e.conftest import (
    auth,
    bruteforce_log,
    count_alerts,
    register_and_login,
    setup_admin_org,
    upload_log,
    wait_for,
)

pytestmark = pytest.mark.e2e


@pytest.mark.asyncio
async def test_flow_onboarding_end_to_end(client):
    # --- 1. New user registers -------------------------------------------------
    email, token = await register_and_login(client)

    me = await client.get("/api/v1/auth/me", headers=auth(token))
    assert me.status_code == 200
    assert me.json()["email"] == email

    # --- 2. Creates their first organization -----------------------------------
    org = await client.post(
        "/api/v1/organizations",
        json={"name": "E2E-Onboarding-Org"},
        headers=auth(token),
    )
    assert org.status_code == 201
    org_id = org.json()["id"]
    assert org.json()["role"] == "admin"

    # --- 3. Registers a monitoring source --------------------------------------
    src = await client.post(
        f"/api/v1/organizations/{org_id}/sources",
        headers=auth(token),
        json={"name": "e2e-srv", "hostname": "e2e-host", "platform": "linux"},
    )
    assert src.status_code == 201, src.text
    source_id = src.json()["source"]["id"]
    assert src.json()["source"]["status"] == "never_connected"

    # --- 4. Simulates a collector heartbeat ------------------------------------
    collector_key = src.json()["initial_credential"]["key"]
    hb = await client.post(
        "/api/v1/sources/heartbeat",
        headers={"X-Collector-Key": collector_key},
        json={"agent_version": "0.1.0"},
    )
    assert hb.status_code == 200

    detail = await client.get(
        f"/api/v1/organizations/{org_id}/sources/{source_id}",
        headers=auth(token),
    )
    assert detail.json()["status"] == "online"

    # --- 5. Submits a brute-force log ------------------------------------------
    upload = await upload_log(
        client,
        token,
        org_id,
        content=bruteforce_log(source_ip="192.0.2.15", username="admin"),
        source_hostname="e2e-host",
    )
    assert upload["batch"]["accepted_count"] == 5
    assert upload["batch"]["status"] == "completed"

    # --- 6. Detection worker produces alerts (async) ---------------------------
    async def _has_alerts() -> bool:
        return await count_alerts(client, token, org_id) > 0

    await wait_for(
        _has_alerts,
        timeout=20.0,
        interval=0.5,
        description="detection worker to create at least one alert",
    )

    alert_count = await count_alerts(client, token, org_id, rule_code="SSH_BRUTE_FORCE")
    assert alert_count >= 1

    # --- 7. Investigation ------------------------------------------------------
    alerts = await client.get(
        f"/api/v1/organizations/{org_id}/alerts",
        headers=auth(token),
        params={"rule_code": "SSH_BRUTE_FORCE"},
    )
    alert_id = alerts.json()["items"][0]["id"]

    detail = await client.get(
        f"/api/v1/organizations/{org_id}/alerts/{alert_id}",
        headers=auth(token),
    )
    assert detail.status_code == 200
    alert = detail.json()
    assert alert["source_ip"] == "192.0.2.15"
    assert alert["username"] == "admin"
    assert alert["event_count"] >= 5

    # Timeline has evidence
    timeline = await client.get(
        f"/api/v1/organizations/{org_id}/alerts/{alert_id}/timeline",
        headers=auth(token),
    )
    assert timeline.status_code == 200
    assert len(timeline.json()["items"]) >= 5

    # --- 8. Acknowledges -------------------------------------------------------
    ack = await client.patch(
        f"/api/v1/organizations/{org_id}/alerts/{alert_id}",
        headers=auth(token),
        json={"status": "acknowledged"},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"