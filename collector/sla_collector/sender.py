"""HTTP client for batch uploads and heartbeats."""
import logging

import httpx

from sla_collector import __version__
from sla_collector.config import Config
from sla_collector.state import PendingBatch

logger = logging.getLogger(__name__)


class Sender:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._headers = {"X-Collector-Key": config.collector_key}

    async def send_batch(self, batch: PendingBatch) -> bool:
        """Returns True if the batch should be deleted from the local queue.

        - 2xx → success, delete
        - 400 / 413 / 422 → permanent failure; delete anyway (server rejected
          content, retrying is futile) and log loudly
        - 401 / 403 → the key is bad; do NOT delete (data must be preserved
          until operator fixes credentials)
        - other → transient; retry
        """
        payload = {
            "batch_uid": batch.batch_uid,
            "events": [
                {"format": "linux_auth", "raw_line": line, "file_hint": hint}
                for line, hint in batch.events
            ],
        }
        url = f"{self.config.api_url}/api/v1/ingest/batch"
        try:
            async with httpx.AsyncClient(timeout=self.config.http_timeout_seconds) as client:
                resp = await client.post(url, headers=self._headers, json=payload)
        except httpx.HTTPError as exc:
            logger.warning(
                "batch_send_network_error",
                extra={"batch_uid": batch.batch_uid, "error": str(exc)},
            )
            return False

        if 200 <= resp.status_code < 300:
            body = resp.json() if resp.content else {}
            accepted = body.get("batch", {}).get("accepted_count", "?")
            rejected = body.get("batch", {}).get("rejected_count", "?")
            logger.info(
                "batch_sent",
                extra={
                    "batch_uid": batch.batch_uid,
                    "events": len(batch.events),
                    "accepted": accepted,
                    "rejected": rejected,
                },
            )
            return True

        if resp.status_code in (400, 413, 422):
            logger.error(
                "batch_rejected_permanently",
                extra={
                    "batch_uid": batch.batch_uid,
                    "status": resp.status_code,
                    "body": resp.text[:500],
                },
            )
            return True  # delete — no point retrying malformed data

        if resp.status_code in (401, 403):
            logger.error(
                "batch_auth_failed",
                extra={"batch_uid": batch.batch_uid, "status": resp.status_code},
            )
            return False  # preserve data until operator rotates key

        logger.warning(
            "batch_send_transient",
            extra={"batch_uid": batch.batch_uid, "status": resp.status_code},
        )
        return False

    async def send_heartbeat(self) -> int:
        """Returns HTTP status code, or 0 for network error."""
        url = f"{self.config.api_url}/api/v1/sources/heartbeat"
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    url,
                    headers=self._headers,
                    json={"agent_version": __version__},
                )
            return resp.status_code
        except httpx.HTTPError as exc:
            logger.warning("heartbeat_network_error", extra={"error": str(exc)})
            return 0