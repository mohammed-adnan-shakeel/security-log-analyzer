# Test Coverage Audit — V1 Release Acceptance Criteria

**Generated:** 2026-12-01 (Phase 7.1)
**Updated:** 2026-12-04 (Phase 7.6 — real-HTTP E2E testing)
**Backend regression:** 145 passed, 9 E2E skipped
**E2E suite:** 9 tests passed separately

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
| 7 | Security-relevant actions are audited | ✅ | `test_audit.py`: login success/failure, source creation, alert status change, rule update, and logout. |
| 8 | Rate limiting | ✅ | `test_rate_limit.py::test_login_rate_limited`, `test_register_rate_limited` (this phase). |
| 9 | Analysts can manage investigations | ✅ | `test_alerts_api.py::test_update_alert_status`, `test_invalid_status_rejected` |
| 10 | Cross-organization data access prevented | ✅ | Covered per-endpoint. Cross-tenant gaps for `/batches`, `/credentials`, `/events/{id}`, `/rules/{id}` closed by `tests/acceptance/test_functional_ac.py` in this phase. |
| 11 | Duplicate submissions handled safely | ✅ | `test_ingestion.py::test_reupload_same_file_dedupes`, `test_collector_ingestion.py::test_collector_batch_idempotent_on_same_uid`, `test_collector_batch_different_uid_same_lines_dedupes`, `test_functional_ac.py::test_functional_11_same_uid_different_payload_returns_cached` |
| 12 | Failed submissions can be retried | ⚠️ | Collector retry logic tested (`test_sender.py`). Backend re-accepts after retry (`test_collector_batch_idempotent_on_same_uid`). End-to-end client-disconnect-and-retry covered in §7.2. |
| 13 | Collector restarts do not cause uncontrolled data loss | ⚠️ | Checkpoint persistence tested (`test_state.py::test_checkpoint_persists`). Full restart-during-active-read cycle covered in §7.2. |
| 14 | Log rotation handled | ✅ | `test_tailer.py::test_handles_log_rotation`, `test_partial_line_not_returned` |
| 15 | Worker restarts recover pending events | ✅ | Happy path: `test_worker_marks_events_processed`. Crash-mid-batch: `test_functional_ac.py::test_reliability_15_worker_crash_keeps_events_pending` (this phase). |
| 16 | Malformed input does not crash app | ✅ | Parser: `test_linux_auth_parser.py::test_malformed_line_skipped`, `test_json_csv_parsers.py`. Endpoint: `test_reliability_ac.py::test_reliability_6_malformed_json`, `test_reliability_6_bad_encoding_400` (this phase). |
| 17 | Database failures visible and recoverable | ✅ | `/health/ready` performs live `SELECT 1` and reports `not_ready` on failure (`api/v1/health.py`). Full cycle verified end-to-end by `scripts/fault_inject.py` — pre-fault ready → fault → not_ready → recovery → ready. Runbook at `docs/OPERATIONS.md §4`. |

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
| 7 | Security-relevant actions are audited | ✅ | Six tests in `backend/tests/test_audit.py`: login success/failure, source creation, alert status change, rule update, and logout. |
| 8 | Rate limiting | ✅ | Two tests in `backend/tests/test_rate_limit.py`: login and registration rate limits. |

---

## §15.4 Performance Acceptance

All criteria deferred to **§7.3**. Targets to be established by load
testing and documented in `docs/PERFORMANCE.md`.

---

## Phase 7.6 — End-to-End Testing

Phase 7.6 introduces real-HTTP E2E testing against a running backend, detection worker, and PostgreSQL database using an isolated Docker Compose environment.

**Test location:** `backend/tests/e2e/`

**Test infrastructure:**
- `httpx.AsyncClient` for real HTTP requests.
- Pytest asynchronous fixtures.
- Docker Compose for backend, worker, and PostgreSQL.
- `--api-url` for connecting to a running backend.
- Unique test users and organizations to prevent data collisions.

### E2E coverage

| Workflow | Test cases | Coverage |
|---|---:|---|
| User onboarding | 1 | Registration, organization creation, source registration, heartbeat, ingestion, detection, investigation, acknowledgement |
| Organization isolation | 2 | Organization data isolation and cross-tenant access prevention |
| Detection rules | 2 | Disabling and re-enabling detection rules |
| Session lifecycle | 3 | Refresh-token rotation, logout revocation, access-token validity |
| Concurrent ingestion | 1 | Concurrent batch processing and duplicate prevention |
| **Total** | **9** | |

### E2E test inventory

- `test_flow_onboarding.py::test_flow_onboarding_end_to_end`
- `test_flow_isolation.py::test_flow_two_orgs_are_isolated`
- `test_flow_isolation.py::test_flow_cross_tenant_url_returns_404`
- `test_flow_detection.py::test_flow_disable_rule_suppresses_new_alerts`
- `test_flow_detection.py::test_flow_re_enable_rule_resumes_detection`
- `test_flow_session.py::test_flow_refresh_rotation_invalidates_old_token`
- `test_flow_session.py::test_flow_logout_revokes_refresh_token`
- `test_flow_session.py::test_flow_access_token_still_valid_after_logout`
- `test_flow_concurrent.py::test_flow_concurrent_batches_all_succeed`

### E2E execution

The E2E suite is skipped during the default pytest run unless `--api-url` is supplied.

Run the complete E2E environment:

```bash
backend/scripts/run_e2e.sh
```

Run against an existing backend:

```bash
pytest tests/e2e/ --api-url=http://localhost:58000 -v
```

The E2E Docker environment uses a dedicated Compose project and isolated database to protect development data.

## Test inventory

| Test group | Result | Notes |
|---|---:|---|
| Backend regression suite | **145 passed, 9 skipped** | E2E tests skipped without `--api-url` |
| E2E suite | **9 passed** | Executed separately against real Docker infrastructure |
| Operational script tests | **21 passed** | Included in backend regression suite |
| Audit and rate-limit tests | **8 passed** | Included in backend regression suite |

### Phase 7.6 verification

- Nine E2E tests passed against the isolated Docker environment.
- Backend health readiness verified before E2E execution.
- Database migrations applied during test environment startup.
- Docker cleanup configured for normal exits and interruptions.
- Development database protected through a separate Compose project.
- Regular backend regression suite completed with 145 passed and 9 expected E2E skips.

## Deferrals with resolutions

| Gap | Resolution | Phase |
|---|---|---|
| Security headers | Implemented CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, and production-only HSTS; covered by `test_security_headers.py` | 7.4 (resolved) |
| Collector retry after client disconnect | Add `test_reliability.py` | 7.2 |
| Collector restart mid-batch | Add `test_reliability.py` | 7.2 |
| Performance baselines | Add `bench/run.py` + `docs/PERFORMANCE.md` | 7.3 |

## How to run this suite

```bash
cd backend
pytest -q                                       # full suite
pytest tests/acceptance/ -v                     # acceptance suite only
pytest tests/acceptance/test_security_ac.py -v  # security only
