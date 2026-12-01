# Test Coverage Audit — V1 Release Acceptance Criteria

**Generated:** 2026-12-01 (Phase 7.1)  
**Updated:** 2026-12-01 (Phase 7.4 — audit + rate limit + security headers)  
**Test count after 7.4:** ~120 backend + 12 collector

This document maps every acceptance criterion from the Phase 6 report §15
to its automated test coverage. It is the release gate for V1: no criterion
is "done" until it has a passing test **or** a documented deferral with a
named future sub-phase.

Legend:
- ✅ — Covered by one or more passing tests
- ⚠️ — Implementation correct; coverage partial (tests added this phase to
  close, or named future phase)
- ❌ — Real gap; assigned to a specific sub-phase

---

## §15.1 Functional Acceptance

| # | Criterion | Status | Coverage |
|---|---|---|---|
| 1 | Users can register and authenticate | ✅ | `test_auth.py::test_register_and_login`, `test_refresh_rotates_and_invalidates_old`, `test_logout_revokes_refresh` |
| 2 | Organizations can register monitoring sources | ✅ | `test_sources.py::test_create_source_returns_one_time_credential`, `test_create_source_duplicate_name_conflict` |
| 3 | Collectors can authenticate | ✅ | `test_sources.py::test_heartbeat_updates_source_status`, `test_heartbeat_with_bad_key_401`, `test_collector_ingestion.py::test_collector_batch_creates_events` |
| 4 | Live events received and stored | ✅ | `test_collector_ingestion.py::test_collector_batch_creates_events` |
| 5 | Historical logs can be uploaded | ✅ | `test_ingestion.py::test_upload_linux_auth_creates_events`, `test_upload_json_dedup_within_file` |
| 6 | Supported event types normalized | ✅ | `test_linux_auth_parser.py` (11), `test_json_csv_parsers.py` (7) |
| 7 | Security-relevant actions are audited | ✅ | `test_audit.py::test_audit_login_success`, `test_audit_login_failure`, `test_audit_source_create`, `test_audit_alert_status_change`, `test_audit_rule_update`, `test_audit_logout` (this phase). |
| 8 | Rate limiting | ✅ | `test_rate_limit.py::test_login_rate_limited`, `test_register_rate_limited` (this phase). |
| 9 | Analysts can manage investigations | ✅ | `test_alerts_api.py::test_update_alert_status`, `test_invalid_status_rejected` |
| 10 | Cross-organization data access prevented | ✅ | Covered per-endpoint. Cross-tenant gaps for `/batches`, `/credentials`, `/events/{id}`, `/rules/{id}` closed by `tests/acceptance/test_functional_ac.py` in this phase. |
| 11 | Duplicate submissions handled safely | ✅ | `test_ingestion.py::test_reupload_same_file_dedupes`, `test_collector_ingestion.py::test_collector_batch_idempotent_on_same_uid`, `test_collector_batch_different_uid_same_lines_dedupes`, `test_functional_ac.py::test_functional_11_same_uid_different_payload_returns_cached` |
| 12 | Failed submissions can be retried | ⚠️ | Collector retry logic tested (`test_sender.py`). Backend re-accepts after retry (`test_collector_batch_idempotent_on_same_uid`). End-to-end client-disconnect-and-retry covered in §7.2. |
| 13 | Collector restarts do not cause uncontrolled data loss | ⚠️ | Checkpoint persistence tested (`test_state.py::test_checkpoint_persists`). Full restart-during-active-read cycle covered in §7.2. |
| 14 | Log rotation handled | ✅ | `test_tailer.py::test_handles_log_rotation`, `test_partial_line_not_returned` |
| 15 | Worker restarts recover pending events | ✅ | Happy path: `test_worker_marks_events_processed`. Crash-mid-batch: `test_functional_ac.py::test_reliability_15_worker_crash_keeps_events_pending` (this phase). |
| 16 | Malformed input does not crash app | ✅ | Parser: `test_linux_auth_parser.py::test_malformed_line_skipped`, `test_json_csv_parsers.py`. Endpoint: `test_reliability_ac.py::test_reliability_6_malformed_json`, `test_reliability_6_bad_encoding_400` (this phase). |
| 17 | Database failures visible and recoverable | ⚠️ | Health endpoint reports DB status (`api/v1/health.py`). Fault-injection recovery covered in §7.5. |

---

## §15.2 Reliability Acceptance

Rows 1–7 in §15.2 mirror §15.1 rows 11–17 — see those references.

---

## §15.3 Security Acceptance

| # | Criterion | Status | Coverage |
|---|---|---|---|
| 1 | No plaintext passwords or collector secrets | ✅ | DB-level verification: `test_security_ac.py::test_security_1_passwords_argon2id_at_rest`, `test_security_1_refresh_tokens_hashed_at_rest`, `test_security_1_collector_keys_hashed_at_rest` (this phase). |
| 2 | Organization isolation is tested | ✅ | See §15.1.10. |
| 3 | API authorization is tested | ✅ | Auth-required: all endpoints (401 tests). Admin-only enforcement: `test_sources.py::test_cross_tenant_cannot_see_source`. Analyst denial: `test_security_ac.py::test_security_3_analyst_cannot_modify_rules` (this phase). |
| 4 | Uploaded files cannot execute | ✅ | `test_security_ac.py::test_security_4_uploaded_payload_treated_as_data` (this phase). |
| 5 | Credentials can be revoked | ✅ | `test_sources.py::test_rotate_credential_invalidates_old`, `test_collector_ingestion.py::test_revoked_key_cannot_submit`. |
| 6 | Sensitive event fields are sanitized | ✅ | `test_security_ac.py::test_security_6_password_redacted_from_raw_event` (this phase). |
| 7 | Security-relevant actions are audited | ❌ | **Gap.** `audit_logs` table exists but no service writes to it. **Resolution:** §7.4 — add audit calls in `auth_service`, `source_service`, `alert_service`. |
| 8 | Rate limiting | ❌ | **Gap.** No rate limiting middleware. **Resolution:** §7.4. |

---

## §15.4 Performance Acceptance

All criteria deferred to **§7.3**. Targets to be established by load
testing and documented in `docs/PERFORMANCE.md`.

---

## Test inventory

| Phase | Backend | Collector |
|---|---|---|
| 2 — auth / orgs | 14 | — |
| 3 — ingestion | 25 | — |
| 4 — sources / collector ingest | 12 | 12 |
| 5 — detection / alerts / rules | 25 | — |
| 6.3 — dashboard | 3 | — |
| 6.6 — events severity filter | 3 | — |
| **7.1 — acceptance gaps** | **14** | — |
| **Total** | **~104** | **12** |

---

## Deferrals with resolutions

| Gap | Resolution | Phase |
|---|---|---|
| Audit log not populated | Add calls in `auth_service`, `source_service`, `alert_service` | 7.4 |
| Rate limiting missing | Add middleware (slowapi or hand-rolled) | 7.4 |
| Security headers missing | Add `HSTS`, `CSP`, `X-Frame-Options`, `X-Content-Type-Options` middleware | 7.4 |
| Collector retry after client disconnect | Add `test_reliability.py` | 7.2 |
| Collector restart mid-batch | Add `test_reliability.py` | 7.2 |
| DB failure recovery | Add `scripts/fault_inject.py` + `docs/OPERATIONS.md` | 7.5 |
| Performance baselines | Add `bench/run.py` + `docs/PERFORMANCE.md` | 7.3 |

---

## How to run this suite

```bash
cd backend
pytest -q                                       # full suite
pytest tests/acceptance/ -v                     # acceptance suite only
pytest tests/acceptance/test_security_ac.py -v  # security only