"""Flow 6b: concurrent collector batches — no duplicates, no races."""
import asyncio
import uuid

import pytest

from tests.e2e.conftest import (
    auth,
    setup_admin_org,
)

pytestmark = pytest.mark.e2e

CONCURRENT_BATCHES = 10
EVENTS_PER_BATCH = 10


def _batch_payload(idx: int) -> dict:
    """Unique lines per batch to avoid event_uid dedup across batches."""
    return {
        "batch_uid": uuid.uuid4().hex,
        "events": [
            {
                "format": "linux_auth",
                "raw_line": (
                    f"Nov 30 10:00:{j:02d} e2e-host sshd[1]: Failed password "
                    f"for user-{idx}-{j} from 198.51.100.{idx} "
                    f"port {10000 + idx * 100 + j} ssh2"
                ),
                "file_hint": "/var/log/auth.log",
            }
            for j in range(EVENTS_PER_BATCH)
        ],
    }


@pytest.mark.asyncio
async def test_flow_concurrent_batches_all_succeed(client):
    token, org_id, _ = await setup_admin_org(client)
    src = await client.post(
        f"/api/v1/organizations/{org_id}/sources",
        headers=auth(token),
        json={"name": "e2e-concurrent-src", "hostname": "concurrent-host"},
    )
    assert src.status_code == 201
    collector_key = src.json()["initial_credential"]["key"]

    async def _submit(idx: int) -> int:
        resp = await client.post(
            "/api/v1/ingest/batch",
            headers={"X-Collector-Key": collector_key},
            json=_batch_payload(idx),
        )
        return resp.status_code

    statuses = await asyncio.gather(
        *[_submit(i) for i in range(CONCURRENT_BATCHES)]
    )
    assert all(s == 202 for s in statuses), statuses

    # All events stored, no duplicates
    listing = await client.get(
        f"/api/v1/organizations/{org_id}/events",
        headers=auth(token),
        params={"limit": 200},
    )
    assert listing.status_code == 200
    events = listing.json()["items"]
    assert len(events) == CONCURRENT_BATCHES * EVENTS_PER_BATCH

    uids = [e["event_uid"] for e in events]
    assert len(set(uids)) == len(uids), "duplicate event_uid found"

    # All 10 ingestion batches recorded
    batches = await client.get(
        f"/api/v1/ingest/organizations/{org_id}/batches",
        headers=auth(token),
    )
    assert batches.status_code == 200
    assert len(batches.json()) == CONCURRENT_BATCHES