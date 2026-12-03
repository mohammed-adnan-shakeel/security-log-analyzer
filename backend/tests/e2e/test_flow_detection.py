"""Flow 3: detection rule tuning affects subsequent detections.

Uses different source IPs across uploads to avoid alert dedup_key collisions
(the dedup key includes source_ip, so a rule change is observable).
"""
import asyncio

import pytest

from tests.e2e.conftest import (
    auth,
    bruteforce_log,
    count_alerts,
    find_rule,
    setup_admin_org,
    upload_log,
    wait_for,
)

pytestmark = pytest.mark.e2e


@pytest.mark.asyncio
async def test_flow_disable_rule_suppresses_new_alerts(client):
    token, org_id, _ = await setup_admin_org(client)

    # Trigger initial alert
    await upload_log(
        client, token, org_id,
        content=bruteforce_log(source_ip="192.0.2.20", username="u1"),
        source_hostname="detect-1",
    )
    await wait_for(
        lambda: _at_least_one(client, token, org_id),
        description="initial alert",
    )
    before = await count_alerts(client, token, org_id, rule_code="SSH_BRUTE_FORCE")
    assert before >= 1

    # Disable SSH_BRUTE_FORCE
    rule = await find_rule(client, token, org_id, "SSH_BRUTE_FORCE")
    patch = await client.patch(
        f"/api/v1/organizations/{org_id}/rules/{rule['id']}",
        headers=auth(token),
        json={"enabled": False},
    )
    assert patch.status_code == 200
    assert patch.json()["enabled"] is False

    # Upload with a DIFFERENT attacker — dedup_key won't collide,
    # so any new alert would be visible
    await upload_log(
        client, token, org_id,
        content=bruteforce_log(source_ip="192.0.2.21", username="u2"),
        source_hostname="detect-2",
    )

    # Give the worker a generous window to process. The worker polls
    # every 1s in the test compose — 4s is well beyond sufficient.
    await asyncio.sleep(4.0)

    after = await count_alerts(client, token, org_id, rule_code="SSH_BRUTE_FORCE")
    assert after == before, (
        f"Rule was disabled but alert count changed: {before} -> {after}"
    )


@pytest.mark.asyncio
async def test_flow_re_enable_rule_resumes_detection(client):
    token, org_id, _ = await setup_admin_org(client)

    # Disable up front
    rule = await find_rule(client, token, org_id, "SSH_BRUTE_FORCE")
    await client.patch(
        f"/api/v1/organizations/{org_id}/rules/{rule['id']}",
        headers=auth(token),
        json={"enabled": False},
    )

    # Upload while disabled — no alert
    await upload_log(
        client, token, org_id,
        content=bruteforce_log(source_ip="192.0.2.30", username="u3"),
        source_hostname="detect-3",
    )
    await asyncio.sleep(3.0)
    assert await count_alerts(client, token, org_id, rule_code="SSH_BRUTE_FORCE") == 0

    # Re-enable
    await client.patch(
        f"/api/v1/organizations/{org_id}/rules/{rule['id']}",
        headers=auth(token),
        json={"enabled": True},
    )

    # Upload while enabled — alert appears
    await upload_log(
        client, token, org_id,
        content=bruteforce_log(source_ip="192.0.2.31", username="u4"),
        source_hostname="detect-4",
    )
    await wait_for(
        lambda: _at_least_one(client, token, org_id),
        description="alert after rule re-enable",
    )
    assert await count_alerts(client, token, org_id, rule_code="SSH_BRUTE_FORCE") >= 1


async def _at_least_one(client, token, org_id):
    return (await count_alerts(client, token, org_id, rule_code="SSH_BRUTE_FORCE")) >= 1