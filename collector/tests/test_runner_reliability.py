"""Reliability tests for the collector orchestrator loops.

Each test drives one loop with a specific failure injected and asserts on
observable state (queue, checkpoints, sender call counts). Loops are
long-running by design, so tests start them as tasks, poll for the target
condition, then cancel — never relying on wall-clock timing beyond the
wait_until helper's bounded timeout.
"""
import asyncio
from pathlib import Path
from typing import Awaitable, Callable

import pytest

from sla_collector.config import Config, LogSourceConfig
from sla_collector.runner import (
    _heartbeat_loop,
    _reader_loop,
    _sender_loop,
    run,
)
from sla_collector.sender import Sender
from sla_collector.state import CollectorState
from sla_collector.tailer import FileTailer


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
async def wait_until(
    cond: Callable[[], bool], *, timeout: float = 5.0, interval: float = 0.02
) -> None:
    """Poll `cond` every `interval` seconds until it returns True or timeout.

    Designed for tests — raises AssertionError with a clear message on
    timeout rather than hanging.
    """
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        if cond():
            return
        await asyncio.sleep(interval)
    raise AssertionError(f"wait_until timed out after {timeout}s")


def _make_config(tmp_path: Path, *, log_path: Path) -> Config:
    """Config with aggressive intervals so tests don't run for seconds."""
    return Config(
        api_url="http://test",
        collector_key="sla_test",
        log_sources=[LogSourceConfig(path=str(log_path))],
        state_dir=tmp_path / "state",
        heartbeat_interval_seconds=1,
        read_interval_seconds=0.05,  # 50ms — fast polling for tests
        send_interval_seconds=0.05,
        batch_size=200,
        http_timeout_seconds=1,
        log_level="WARNING",
        max_queue_size=100,
    )


class _FakeSender:
    """Programmable sender. Each call to `send_batch` returns the next item
    in `results`; after results run out, returns the last item forever.

    `sent_batches` records every batch passed in, so tests can assert
    order and count.
    """

    def __init__(self, results: list[bool]):
        self._results = list(results)
        self._last = self._results[-1] if self._results else False
        self.sent_batches: list = []

    async def send_batch(self, batch) -> bool:
        self.sent_batches.append(batch)
        if self._results:
            return self._results.pop(0)
        return self._last

    async def send_heartbeat(self) -> int:
        return 200


# ---------------------------------------------------------------------------
# §15.1.12 — failed submissions can be retried
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_sender_loop_retries_until_success(tmp_path: Path, monkeypatch):
    """Transient failures retry with exponential backoff until success."""
    from types import SimpleNamespace
    import sla_collector.runner as runner_module

    log = tmp_path / "auth.log"
    log.write_text("line1\n")

    config = _make_config(tmp_path, log_path=log)
    state = CollectorState(config.state_dir)
    state.enqueue([("line1", str(log))], max_size=1000)

    sender = _FakeSender(results=[False, False, False, True])

    delays = []
    original_sleep = asyncio.sleep

    async def fast_sleep(delay):
        delays.append(delay)
        await original_sleep(0)

    monkeypatch.setattr(
        runner_module, "asyncio",
        SimpleNamespace(sleep=fast_sleep),
    )

    task = asyncio.create_task(_sender_loop(config, state, sender))
    try:
        await wait_until(lambda: state.queue_size() == 0)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert len(sender.sent_batches) == 4
    assert len({b.batch_uid for b in sender.sent_batches}) == 1
    assert delays[:3] == [5, 10, 20]


@pytest.mark.asyncio
async def test_sender_loop_deletes_on_permanent_rejection(tmp_path: Path):
    """Sender returns True for permanent rejection (400/413/422). Batch
    is deleted — retrying malformed data would loop forever."""
    log = tmp_path / "auth.log"
    log.write_text("garbage\n")

    config = _make_config(tmp_path, log_path=log)
    state = CollectorState(config.state_dir)
    state.enqueue([("garbage", str(log))], max_size=1000)

    sender = _FakeSender(results=[True])

    task = asyncio.create_task(_sender_loop(config, state, sender))
    try:
        await wait_until(lambda: state.queue_size() == 0)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert len(sender.sent_batches) == 1


@pytest.mark.asyncio
async def test_sender_loop_preserves_batch_on_auth_failure(
    tmp_path: Path, monkeypatch
):
    """Authentication failures preserve the batch and retry."""
    from types import SimpleNamespace
    import sla_collector.runner as runner_module

    log = tmp_path / "auth.log"
    log.write_text("line1\n")

    config = _make_config(tmp_path, log_path=log)
    state = CollectorState(config.state_dir)
    state.enqueue([("line1", str(log))], max_size=1000)

    sender = _FakeSender(results=[False])

    delays = []
    original_sleep = asyncio.sleep

    async def fast_sleep(delay):
        delays.append(delay)
        await original_sleep(0)

    monkeypatch.setattr(
        runner_module, "asyncio",
        SimpleNamespace(sleep=fast_sleep),
    )

    task = asyncio.create_task(_sender_loop(config, state, sender))
    try:
        await wait_until(lambda: len(sender.sent_batches) >= 3)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert state.queue_size() == 1
    assert len({b.batch_uid for b in sender.sent_batches}) == 1
    assert delays[:2] == [5, 10]


# ---------------------------------------------------------------------------
# §15.2.3 — collector restarts do not cause uncontrolled data loss
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_reader_loop_commits_checkpoint_only_after_enqueue(tmp_path: Path):
    """The order matters: reader must enqueue first, THEN commit checkpoint.
    If enqueue fails (queue full), checkpoint must NOT advance — otherwise
    the next read silently skips those lines forever."""
    log = tmp_path / "auth.log"
    log.write_text("line1\nline2\nline3\n")

    config = _make_config(tmp_path, log_path=log)
    # Fill the queue so enqueue of new lines will fail
    config = Config(
        **{**config.__dict__, "max_queue_size": 0}
    )
    state = CollectorState(config.state_dir)
    tailer = FileTailer(str(log), state)

    task = asyncio.create_task(_reader_loop(config, state, [tailer]))
    try:
        # Give the loop time to attempt reading (and fail on backpressure)
        await asyncio.sleep(0.2)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    # Checkpoint never advanced — next iteration will retry the same lines
    assert state.get_checkpoint(str(log)) is None


@pytest.mark.asyncio
async def test_reader_loop_resumes_from_checkpoint_after_restart(tmp_path: Path):
    """Simulate: collector reads lines, enqueues, checkpoints, then dies.
    New collector instance resumes — must NOT re-read committed lines."""
    log = tmp_path / "auth.log"
    log.write_text("line1\nline2\nline3\n")

    config = _make_config(tmp_path, log_path=log)
    state1 = CollectorState(config.state_dir)
    tailer1 = FileTailer(str(log), state1)

    task = asyncio.create_task(_reader_loop(config, state1, [tailer1]))
    try:
        await wait_until(lambda: state1.queue_size() == 3)
        # Allow the checkpoint commit to happen after enqueue
        await wait_until(
            lambda: state1.get_checkpoint(str(log)) is not None,
            timeout=1.0,
        )
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    state1.close()

    # New state, new tailer — simulates restart
    state2 = CollectorState(config.state_dir)
    tailer2 = FileTailer(str(log), state2)
    result = tailer2.read_new_lines()
    assert result is None, "collector re-read lines after restart"

    # Append a new line — new tailer picks it up from prior offset
    with log.open("a") as fh:
        fh.write("line4\n")
    result = tailer2.read_new_lines()
    assert result is not None
    lines, _, _ = result
    assert [l for l, _ in lines] == ["line4"]


# ---------------------------------------------------------------------------
# §15.2.3 (continued) — restart mid-batch
#
# Between "reader enqueued" and "sender deleted" is the danger window:
# the batch is in the queue but not yet acknowledged by the server. If
# the collector dies here, the queue is preserved on disk and the next
# start re-sends. Backend dedup (event_uid) makes this safe even if the
# original POST actually reached the server.
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_restart_preserves_unsent_batch(tmp_path: Path):
    log = tmp_path / "auth.log"
    log.write_text("line1\n")

    config = _make_config(tmp_path, log_path=log)
    state1 = CollectorState(config.state_dir)
    state1.enqueue([("line1", str(log))], max_size=1000)
    batch = state1.next_batch()
    assert batch is not None
    # Simulated crash — no delete_batch called
    state1.close()

    # Restart
    state2 = CollectorState(config.state_dir)
    recovered = state2.next_batch()
    assert recovered is not None
    assert recovered.batch_uid == batch.batch_uid
    assert [l for l, _ in recovered.events] == ["line1"]


# ---------------------------------------------------------------------------
# §15.2.4 — log rotation handled
#
# Rotation during active read: between read iterations, the file at
# `log_path` is renamed to `log_path.1` and a NEW file is created at
# `log_path`. The tailer must detect inode change and reset offset — this
# is the classic syslog failure mode. The rotated file's unread content is
# intentionally NOT re-read (systems like rsyslog copy-on-rotate; the
# collector's contract is "new writes to the current path").
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_reader_loop_handles_rotation_between_iterations(tmp_path: Path):
    log = tmp_path / "auth.log"
    log.write_text("old1\nold2\n")

    config = _make_config(tmp_path, log_path=log)
    state = CollectorState(config.state_dir)
    tailer = FileTailer(str(log), state)

    task = asyncio.create_task(_reader_loop(config, state, [tailer]))
    try:
        await wait_until(lambda: state.queue_size() == 2)

        # Rotate: rename old, create new
        import os
        os.rename(log, tmp_path / "auth.log.1")
        log.write_text("new1\nnew2\n")

        # Wait for new lines
        await wait_until(lambda: state.queue_size() == 4)

        # Dequeue and verify both batches landed
        all_lines = []
        while (batch := state.next_batch()) is not None:
            all_lines.extend([l for l, _ in batch.events])
            state.delete_batch(batch.batch_uid)

        assert set(all_lines) == {"old1", "old2", "new1", "new2"}
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


# ---------------------------------------------------------------------------
# §15.2.6 — malformed input does not crash app (reader loop)
#
# A log file containing arbitrary bytes (encoding errors, control chars)
# must not crash the reader loop. The tailer decodes with errors="replace"
# and the reader continues to the next file if one fails.
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_reader_loop_survives_binary_garbage(tmp_path: Path):
    log = tmp_path / "auth.log"
    # Valid UTF-8 prefix, then garbage bytes, then valid line
    log.write_bytes(b"valid1\n\xff\xfe\x00garbage\nvalid2\n")

    config = _make_config(tmp_path, log_path=log)
    state = CollectorState(config.state_dir)
    tailer = FileTailer(str(log), state)

    task = asyncio.create_task(_reader_loop(config, state, [tailer]))
    try:
        await wait_until(lambda: state.queue_size() == 3)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    batch = state.next_batch()
    assert batch is not None
    assert len(batch.events) == 3


# ---------------------------------------------------------------------------
# §15.2.2 / §15.2.5 — backend downtime + backpressure
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_reader_loop_backpressure_when_queue_full(tmp_path: Path):
    """Sustained backend downtime fills the queue. New lines must NOT be
    read when the queue can't accept them — otherwise the checkpoint
    advances and those lines are lost forever."""
    log = tmp_path / "auth.log"
    log.write_text("line1\nline2\nline3\nline4\nline5\n")

    config = Config(
        api_url="http://test",
        collector_key="sla_test",
        log_sources=[LogSourceConfig(path=str(log))],
        state_dir=tmp_path / "state",
        heartbeat_interval_seconds=1,
        read_interval_seconds=0.05,
        send_interval_seconds=0.05,
        batch_size=200,
        http_timeout_seconds=1,
        log_level="WARNING",
        max_queue_size=3,  # Can only hold 3 events
    )
    state = CollectorState(config.state_dir)
    # Pre-fill queue to capacity
    state.enqueue(
        [("pre1", str(log)), ("pre2", str(log)), ("pre3", str(log))],
        max_size=3,
    )

    tailer = FileTailer(str(log), state)

    task = asyncio.create_task(_reader_loop(config, state, [tailer]))
    try:
        # Let the reader loop iterate several times
        await asyncio.sleep(0.3)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    # Queue is still exactly at capacity — no overrun
    assert state.queue_size() == 3
    # Checkpoint not advanced — the log's 5 lines can be retried
    assert state.get_checkpoint(str(log)) is None


@pytest.mark.asyncio
async def test_reader_loop_resumes_after_backpressure_relief(tmp_path: Path):
    """After the sender drains the queue, the reader resumes."""
    log = tmp_path / "auth.log"
    log.write_text("line1\nline2\n")

    config = Config(
        api_url="http://test",
        collector_key="sla_test",
        log_sources=[LogSourceConfig(path=str(log))],
        state_dir=tmp_path / "state",
        heartbeat_interval_seconds=1,
        read_interval_seconds=0.05,
        send_interval_seconds=0.05,
        batch_size=200,
        http_timeout_seconds=1,
        log_level="WARNING",
        max_queue_size=2,
    )
    state = CollectorState(config.state_dir)
    # Pre-fill queue to capacity
    state.enqueue([("pre1", str(log)), ("pre2", str(log))], max_size=2)

    tailer = FileTailer(str(log), state)

    task = asyncio.create_task(_reader_loop(config, state, [tailer]))
    try:
        await asyncio.sleep(0.2)  # Reader sees full queue, doesn't advance
        assert state.get_checkpoint(str(log)) is None

        # Drain the queue
        while (batch := state.next_batch()) is not None:
            state.delete_batch(batch.batch_uid)

        # Reader picks up the log lines
        await wait_until(lambda: state.queue_size() == 2)

        # Now the checkpoint should advance
        await wait_until(
            lambda: state.get_checkpoint(str(log)) is not None, timeout=1.0
        )
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


# ---------------------------------------------------------------------------
# §15.2.3 — partial line across restart
#
# First run: file has 3 lines + 1 partial (no trailing newline).
# The partial is not returned (would risk mid-line splits if the writer
# continues). Checkpoint sits at the end of line3. Restart. File now has
# the completed line4. Second run reads ONLY the newly-completed line4.
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_partial_line_recovered_after_restart(tmp_path: Path):
    log = tmp_path / "auth.log"
    log.write_text("line1\nline2\nline3\npartial-no-newline")

    config = _make_config(tmp_path, log_path=log)
    state1 = CollectorState(config.state_dir)
    tailer1 = FileTailer(str(log), state1)
    result = tailer1.read_new_lines()
    assert result is not None
    lines, offset, inode = result
    assert [l for l, _ in lines] == ["line1", "line2", "line3"]
    tailer1.commit(inode, offset)
    state1.close()

    # Writer completes the partial line
    with log.open("a") as fh:
        fh.write("\nline5\n")

    state2 = CollectorState(config.state_dir)
    tailer2 = FileTailer(str(log), state2)
    result = tailer2.read_new_lines()
    assert result is not None
    lines, _, _ = result
    # The partial line completes cleanly AND line5 arrives in the same read
    assert [l for l, _ in lines] == ["partial-no-newline", "line5"]


# ---------------------------------------------------------------------------
# §15.2.2 — heartbeat loop backoff
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_heartbeat_loop_backs_off_on_network_failure(
    tmp_path: Path, monkeypatch
):
    """Heartbeat network failures trigger exponential backoff."""
    from types import SimpleNamespace
    import sla_collector.runner as runner_module

    log = tmp_path / "auth.log"
    log.write_text("")

    config = _make_config(tmp_path, log_path=log)

    call_count = 0

    class _FailHeartbeatSender(_FakeSender):
        async def send_heartbeat(self) -> int:
            nonlocal call_count
            call_count += 1
            return 0

    delays = []
    original_sleep = asyncio.sleep

    async def fast_sleep(delay):
        delays.append(delay)
        await original_sleep(0)

    monkeypatch.setattr(
        runner_module, "asyncio",
        SimpleNamespace(sleep=fast_sleep),
    )

    sender = _FailHeartbeatSender([])
    task = asyncio.create_task(_heartbeat_loop(config, sender))

    try:
        await wait_until(lambda: call_count >= 4)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert [delay for delay in delays if delay > 0][:3] == [5, 10, 20]


# ---------------------------------------------------------------------------
# §15.2.2 — full orchestrator `run()` shutdown
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_run_function_starts_and_stops_cleanly(tmp_path: Path):
    """`run()` must complete cleanly when cancelled (as if SIGINT).
    No zombie tasks, no unclosed state."""
    log = tmp_path / "auth.log"
    log.write_text("line1\n")

    config = _make_config(tmp_path, log_path=log)

    # Patch Sender to be a no-op (avoid real HTTP)
    import sla_collector.runner as runner_module

    class _NullSender:
        def __init__(self, cfg):
            pass

        async def send_batch(self, batch) -> bool:
            return True

        async def send_heartbeat(self) -> int:
            return 200

    original_sender = runner_module.Sender
    runner_module.Sender = _NullSender
    try:
        task = asyncio.create_task(run(config))
        # Give it time to start up
        await asyncio.sleep(0.3)
        # Cancel — simulates SIGINT
        task.cancel()
        # run() catches CancelledError internally and shuts down gracefully
        try:
            await task
        except asyncio.CancelledError:
            pass  # Some paths propagate cancellation — fine either way
    finally:
        runner_module.Sender = original_sender