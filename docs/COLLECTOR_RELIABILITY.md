# Collector Reliability Contract

The collector runs unattended on monitored machines for weeks at a time.
This document specifies its behavior under failure conditions. Every
contract listed here has an automated test in
`collector/tests/test_runner_reliability.py` or `collector/tests/test_sender.py`
(see the audit in `docs/TEST_COVERAGE.md`).

---

## Guarantees

### 1. No silent data loss

An event is deleted from the collector's local queue **only after** the
backend returns a 2xx, 4xx-permanent (400/413/422), or 401/403 that the
operator is expected to fix. Transient errors (5xx, network) preserve the
batch for retry.

**Tested by:** `test_sender_loop_retries_until_success`,
`test_sender_loop_deletes_on_permanent_rejection`,
`test_sender_loop_preserves_batch_on_auth_failure`

### 2. No silent data *duplication* across restarts

The checkpoint (file offset) is committed **only after** events have been
durably enqueued. If the process dies between enqueue and checkpoint, the
lines are re-read on next start and re-enqueued; the backend's `event_uid`
uniqueness absorbs the duplicate at the database layer.

**Tested by:** `test_reader_loop_commits_checkpoint_only_after_enqueue`,
`test_reader_loop_resumes_from_checkpoint_after_restart`,
`test_restart_preserves_unsent_batch`

### 3. Backpressure, not memory blowup

When the local queue reaches `max_queue_size`, the reader stops reading
new log lines. The checkpoint is **not** advanced. Once the sender drains
the queue, the reader resumes from the same offset — no lines are lost,
no memory grows unbounded.

The operating-system file read pointer is advanced by the kernel as log
writers append; the collector doesn't hold the file open. Log writers are
not blocked by a stalled collector.

**Tested by:** `test_reader_loop_backpressure_when_queue_full`,
`test_reader_loop_resumes_after_backpressure_relief`

### 4. Rotation handled cleanly

When the file at the configured path is rotated (renamed + new file
created), the tailer detects the inode change and resets its read offset
to 0. Content written to the **new** file is picked up. Content in the
**rotated** file that was unread at rotation time is not re-read — the
collector's contract is "new writes to the current path."

For systems that need to preserve all rotated-file content, use
`copytruncate` or send the rotated file's remaining tail through a
secondary configured source. Documented limitation.

**Tested by:** `test_reader_loop_handles_rotation_between_iterations`

### 5. Partial lines are never split

A file that ends without a trailing newline (writer mid-flush) is not
read past its last complete line. Once the writer completes the line,
the completed line arrives in the next read. This prevents two events
being created from one logical log line.

**Tested by:** `test_partial_line_recovered_after_restart`

### 6. Malformed input does not crash

Arbitrary bytes in a log file (encoding errors, binary garbage, control
characters) are decoded with `errors="replace"`. The line is stored
verbatim (bounded to 4096 bytes). The reader never raises.

**Tested by:** `test_reader_loop_survives_binary_garbage`

### 7. Heartbeat failures do not cause retry storms

Heartbeat network errors trigger exponential backoff (5s → 10s → 20s →
40s → capped at 60s). The heartbeat never blocks the sender or reader
loops — they run as independent asyncio tasks.

**Tested by:** `test_heartbeat_loop_backs_off_on_network_failure`

### 8. Shutdown is cooperative

`SIGINT` and `SIGTERM` trigger clean shutdown: all loops are cancelled,
the state database is closed. In-flight HTTP requests are abandoned
(batches preserved in queue); in-flight file reads are atomic (partial
reads not enqueued).

**Tested by:** `test_run_function_starts_and_stops_cleanly`

---

## What the collector does *not* guarantee

### No delivery ordering across batches

If the queue has batches [B1, B2, B3] and B1 repeatedly fails but B2
succeeds, B2 may be delivered before B1. The backend assigns
`received_at` per event; the detection engine uses `event_timestamp`
(not `received_at`) for windows and correlation, so ordering at the
backend doesn't affect detection accuracy. Operators who need strict
delivery ordering should rely on `event_timestamp`, not `received_at`.

### No read-after-rotation of the old file's tail

See guarantee #4 above. A rotated file's unread lines at rotation time
are lost unless the operator configures an explicit rotation-aware tail
setup.

### No automatic recovery from deleted state directory

If `state_dir` is deleted, the collector resets all checkpoints and
re-reads from the beginning of each configured log. This is documented
behavior (state is a performance/duplication optimization, not a
security boundary). Backend dedup absorbs the duplicates.

### No blocking of the monitored log writer

The collector never holds file descriptors open. A slow or dead
collector does not slow down `syslog` or `journald` writes. Conversely,
a very fast writer can outpace the collector — if `max_queue_size` is
exceeded, the collector's read lags behind the writer's append. The
operator should size `max_queue_size` to cover the expected downtime
window.

---

## Configuration recommendations

| Scenario | `max_queue_size` | Rationale |
|---|---|---|
| Low-volume server (a few events/min) | 10,000 | Covers ~7 days of buffer at 1 event/min |
| Medium-volume (auth events, ~100/min) | 100,000 | Default. Covers ~16 hours of backend outage |
| High-volume (thousands/min) | 1,000,000 | Local disk use ~200 MB; monitor |

Alerting threshold on queue depth: if `queue_size() > 80% of max` for
more than 5 minutes, the operator should be notified (backend monitoring
hook, deferred to Phase 7.5 operations runbook).

---

## Test coverage cross-reference

| Contract | Test file |
|---|---|
| 1. No silent data loss | `test_sender.py` (4), `test_runner_reliability.py::test_sender_loop_*` (3) |
| 2. No duplication across restart | `test_state.py::test_checkpoint_persists`, `test_runner_reliability.py::test_reader_loop_*` (2), `test_restart_preserves_unsent_batch` |
| 3. Backpressure | `test_state.py::test_enqueue_backpressure`, `test_runner_reliability.py::test_reader_loop_backpressure_*` (2) |
| 4. Rotation | `test_tailer.py::test_handles_log_rotation`, `test_runner_reliability.py::test_reader_loop_handles_rotation_between_iterations` |
| 5. Partial lines | `test_tailer.py::test_partial_line_not_returned`, `test_runner_reliability.py::test_partial_line_recovered_after_restart` |
| 6. Malformed input | `test_runner_reliability.py::test_reader_loop_survives_binary_garbage` |
| 7. Heartbeat backoff | `test_runner_reliability.py::test_heartbeat_loop_backs_off_on_network_failure` |
| 8. Cooperative shutdown | `test_runner_reliability.py::test_run_function_starts_and_stops_cleanly` |