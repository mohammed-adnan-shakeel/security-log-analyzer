"""Async main loops: reader, sender, heartbeat."""
import asyncio
import logging

from sla_collector.config import Config
from sla_collector.sender import Sender
from sla_collector.state import CollectorState
from sla_collector.tailer import FileTailer

logger = logging.getLogger(__name__)

_MAX_BACKOFF = 60


async def _heartbeat_loop(config: Config, sender: Sender) -> None:
    await asyncio.sleep(0)  # yield
    backoff = 0
    while True:
        status = await sender.send_heartbeat()
        if status == 200:
            backoff = config.heartbeat_interval_seconds
        elif status in (401, 403):
            logger.error("heartbeat_auth_failed", extra={"status": status})
            backoff = _MAX_BACKOFF
        elif status == 0:
            backoff = min(max(backoff * 2, 5), _MAX_BACKOFF)
        else:
            backoff = min(max(backoff * 2, 5), _MAX_BACKOFF)
        await asyncio.sleep(backoff)


async def _reader_loop(
    config: Config, state: CollectorState, tailers: list[FileTailer]
) -> None:
    while True:
        for tailer in tailers:
            try:
                result = await asyncio.to_thread(tailer.read_new_lines)
            except Exception as exc:  # noqa: BLE001 — defensive
                logger.exception("tailer_unexpected_error", extra={"path": tailer.path.name})
                continue
            if result is None:
                continue
            lines, new_offset, inode = result
            accepted = state.enqueue(lines, max_size=config.max_queue_size)
            if accepted == len(lines):
                tailer.commit(inode, new_offset)
            elif accepted == 0:
                logger.warning(
                    "queue_full",
                    extra={"size": state.queue_size(), "max": config.max_queue_size},
                )
                break  # skip other tailers this cycle — backpressure
            else:  # partial — should never happen with all-or-nothing enqueue
                logger.error(
                    "enqueue_partial",
                    extra={"accepted": accepted, "requested": len(lines)},
                )
        await asyncio.sleep(config.read_interval_seconds)


async def _sender_loop(config: Config, state: CollectorState, sender: Sender) -> None:
    backoff = config.send_interval_seconds
    while True:
        batch = state.next_batch()
        if batch is None:
            backoff = config.send_interval_seconds
            await asyncio.sleep(config.send_interval_seconds)
            continue
        success = await sender.send_batch(batch)
        if success:
            state.delete_batch(batch.batch_uid)
            backoff = config.send_interval_seconds
        else:
            backoff = min(max(backoff * 2, 5), _MAX_BACKOFF)
        await asyncio.sleep(backoff)


async def run(config: Config) -> None:
    state = CollectorState(config.state_dir)
    sender = Sender(config)
    tailers = [FileTailer(src.path, state) for src in config.log_sources]

    # Startup key validation — fail fast on bad credentials, but tolerate
    # network errors (server may be temporarily down).
    startup_status = await sender.send_heartbeat()
    if startup_status in (401, 403):
        logger.error("startup_key_rejected", extra={"status": startup_status})
        raise SystemExit(2)
    if startup_status == 0:
        logger.warning("startup_network_unreachable")

    logger.info(
        "collector_started",
        extra={
            "api_url": config.api_url,
            "sources": [s.path for s in config.log_sources],
            "state_dir": str(config.state_dir),
        },
    )

    tasks = [
        asyncio.create_task(_heartbeat_loop(config, sender), name="heartbeat"),
        asyncio.create_task(_reader_loop(config, state, tailers), name="reader"),
        asyncio.create_task(_sender_loop(config, state, sender), name="sender"),
    ]

    try:
        await asyncio.gather(*tasks)
    except (asyncio.CancelledError, KeyboardInterrupt):
        logger.info("collector_stopping")
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        state.close()
        logger.info("collector_stopped")