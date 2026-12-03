"""Flow 2: multi-org isolation via real HTTP + Postgres."""
import pytest

from tests.e2e.conftest import (
    auth,
    bruteforce_log,
    count_alerts,
    setup_admin_org,
    upload_log,
    wait_for,
)

pytestmark = pytest.mark.e2e


@pytest.mark.asyncio
async def test_flow_two_orgs_are_isolated(client):
    # --- User A creates org A and data ----------------------------------------
    token_a, org_a, _ = await setup_admin_org(client)
    await upload_log(
        client, token_a, org_a,
        content=bruteforce_log(source_ip="192.0.2.11", username="alice"),
        source_hostname="a-host",
    )
    async def _a_has_alerts():
        return await count_alerts(client, token_a, org_a) > 0
    await wait_for(_a_has_alerts, description="org A alerts")

    # A's events and alerts are present
    a_events = await client.get(
        f"/api/v1/organizations/{org_a}/events", headers=auth(token_a)
    )
    assert a_events.json()["total"] == 5

    # --- User B creates org B --------------------------------------------------
    token_b, org_b, _ = await setup_admin_org(client)

    # B sees empty data across all org-scoped list endpoints
    for path, expected_key in [
        ("events", "total"),
        ("alerts", "total"),
        ("sources", None),
        ("rules", None),
        ("batches", None),
    ]:
        if path == "batches":
            url = f"/api/v1/ingest/organizations/{org_b}/batches"
        else:
            url = f"/api/v1/organizations/{org_b}/{path}"
        resp = await client.get(url, headers=auth(token_b))
        assert resp.status_code == 200, f"{url}: {resp.text}"
        body = resp.json()
        if expected_key:
            assert body[expected_key] == 0, f"{path} not empty for org B"
        elif path == "rules":
            # Rules are seeded per org (4 defaults) — B has *its own* rules,
            # not A's. Verify the rule IDs don't match A's.
            b_rule_ids = {r["id"] for r in body}
            a_rules = await client.get(
                f"/api/v1/organizations/{org_a}/rules", headers=auth(token_a)
            )
            a_rule_ids = {r["id"] for r in a_rules.json()}
            assert b_rule_ids.isdisjoint(a_rule_ids)
        else:
            # sources / batches return lists
            assert body == [], f"{path} not empty for org B"


@pytest.mark.asyncio
async def test_flow_cross_tenant_url_returns_404(client):
    token_a, org_a, _ = await setup_admin_org(client)
    token_b, org_b, _ = await setup_admin_org(client)

    # Create an alert under org A
    await upload_log(
        client, token_a, org_a,
        content=bruteforce_log(),
        source_hostname="a-host",
    )
    async def _a_alert():
        n = await count_alerts(client, token_a, org_a)
        return n > 0
    await wait_for(_a_alert, description="org A alert")

    a_alerts = await client.get(
        f"/api/v1/organizations/{org_a}/alerts", headers=auth(token_a)
    )
    alert_id = a_alerts.json()["items"][0]["id"]

    # B cannot fetch A's alert via the org-scoped URL (it would return
    # 404 because B is not a member of org A — before even checking the alert).
    resp = await client.get(
        f"/api/v1/organizations/{org_a}/alerts/{alert_id}", headers=auth(token_b)
    )
    assert resp.status_code == 404