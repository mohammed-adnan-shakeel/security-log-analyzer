"""Detection worker: pulls pending events, runs rules, links alerts.

Runs as a separate process (see docker-compose ``worker`` service).
Synchronous within a batch — one transaction per batch commit — so a
worker crash mid-batch rolls back cleanly and events stay pending.
"""
import asyncio

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.database.connection import async_session_factory, engine
from app.services import detection_service

configure_logging(settings.log_level)
logger = get_logger(__name__)


async def run_worker() -> None:
    logger.info(
        "detection_worker_started",
        extra={"poll_interval": settings.worker_poll_interval_seconds},
    )
    try:
        while True:
            processed = 0
            try:
                async with async_session_factory() as db:
                    processed = await detection_service.process_pending(db)
            except Exception:  # noqa: BLE001 — worker must not die on transient errors
                logger.exception("worker_batch_failed")

            if processed == 0:
                await asyncio.sleep(settings.worker_poll_interval_seconds)
    finally:
        await engine.dispose()
        logger.info("detection_worker_stopped")


if __name__ == "__main__":
    try:
        asyncio.run(run_worker())
    except KeyboardInterrupt:
        logger.info("detection_worker_interrupted")