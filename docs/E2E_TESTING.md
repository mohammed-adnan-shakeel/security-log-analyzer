# E2E Testing — Phase 7.6

**Status:** Automated suite covering 5 workflows (9 tests). Runs against a real backend, detection worker, and PostgreSQL database using `docker-compose.test.yml`.

---

## 1. What E2E Tests Are

E2E tests verify user-observable behavior over real HTTP against a running application stack.

**What is not covered by E2E tests:**
- Unit tests (`tests/test_*_parser.py`, `tests/test_bench_lib.py`)
- Acceptance tests (`tests/acceptance/*`) using in-process ASGI transport
- Frontend behavior, covered separately through manual testing

**Why both acceptance and E2E tests exist:**
- Acceptance tests run quickly and catch application regressions.
- E2E tests exercise the real backend, worker, database, and HTTP stack.
- E2E tests are intended for pre-release and post-deployment verification.
- Bugs that appear only under real HTTP or asynchronous worker processing can be caught by E2E tests.

---

## 2. How to Run

### One-command execution (recommended)

Run from the repository root:

```bash
backend/scripts/run_e2e.sh
```

The runner automatically:

1. Starts an isolated Docker Compose environment.
2. Starts PostgreSQL and waits for database health.
3. Starts the backend and detection worker.
4. Applies database migrations.
5. Waits for backend health readiness.
6. Executes all nine E2E tests.
7. Removes the E2E containers, network, and anonymous database volume.

### Keep the Docker stack running

For debugging purposes:

```bash
backend/scripts/run_e2e.sh --keep
```

The containers remain running after the tests finish.

Backend API:

```text
http://localhost:58000
```

To stop the E2E environment manually:

```bash
docker compose -p security-log-analyzer-e2e -f docker-compose.test.yml down -v
```

**Note:** The `--keep` option preserves the stack even when tests fail, allowing inspection and debugging.

### Run tests against an existing backend

If the backend, worker, and database are already running, execute the tests directly.

From the `backend` directory:

```bash
python -m pytest tests/e2e/ --api-url=http://localhost:58000 -v
```

The supplied backend must be reachable and connected to an initialized test database.

---

## 3. Port Configuration

The E2E environment uses the following default host ports:

| Service | Host port | Container port |
|---|---:|---:|
| Backend API | 58000 | 8000 |
| PostgreSQL | 55433 | 5432 |

Both host ports can be customized using environment variables.

| Variable | Default | Purpose |
|---|---:|---|
| `E2E_API_PORT` | 58000 | Backend API host port |
| `E2E_DB_PORT` | 55433 | PostgreSQL host port |

Example using Git Bash:

```bash
E2E_API_PORT=58001 E2E_DB_PORT=55434 backend/scripts/run_e2e.sh
```

The internal PostgreSQL connection between Docker services remains on port `5432`.

---

## 4. Test Isolation and Database Safety

The E2E environment uses a dedicated Docker Compose project:

```text
security-log-analyzer-e2e
```

Its PostgreSQL database configuration is:

| Setting | Value |
|---|---|
| Database | `sla_e2e` |
| Username | `sla` |
| Database service | `database` |
| Internal port | `5432` |
| Host port | `55433` by default |

### Isolation safeguards

- E2E services use a dedicated Compose project.
- The E2E database does not reuse the development database volume.
- No named persistent database volume is configured.
- PostgreSQL uses an anonymous volume.
- `docker compose down -v` removes the E2E anonymous volume.
- The runner targets only the E2E Compose project.

**Important:** Never use an unqualified `docker compose down -v` to clean up environments. Always specify the E2E project name and Compose file.

---

## 5. E2E Test Coverage

The suite contains nine tests across five workflows.

| Workflow | Tests | Coverage |
|---|---:|---|
| User onboarding | 1 | Registration, login, organization creation, source registration, heartbeat, log ingestion, detection, investigation, and alert acknowledgement |
| Organization isolation | 2 | Multi-organization data isolation and cross-tenant access prevention |
| Detection rule management | 2 | Disabling and re-enabling detection rules |
| Session lifecycle | 3 | Refresh-token rotation, logout revocation, and access-token validity after logout |
| Concurrent ingestion | 1 | Concurrent batch submission, event persistence, and duplicate prevention |
| **Total** | **9** | |

### Detailed test cases

**User onboarding**
- `test_flow_onboarding_end_to_end`

**Organization isolation**
- `test_flow_two_orgs_are_isolated`
- `test_flow_cross_tenant_url_returns_404`

**Detection rule management**
- `test_flow_disable_rule_suppresses_new_alerts`
- `test_flow_re_enable_rule_resumes_detection`

**Session lifecycle**
- `test_flow_refresh_rotation_invalidates_old_token`
- `test_flow_logout_revokes_refresh_token`
- `test_flow_access_token_still_valid_after_logout`

**Concurrent ingestion**
- `test_flow_concurrent_batches_all_succeed`

---

## 6. Default Pytest Behavior

E2E tests are skipped when `--api-url` is not supplied.

This allows the regular backend test suite to run without requiring Docker or a running E2E environment.

Run the complete backend test suite from the repository root:

```powershell
python -m pytest backend/tests -v
```

Run only the E2E tests against a running backend:

```powershell
python -m pytest backend/tests/e2e --api-url=http://localhost:58000 -v
```

---

## 7. Expected Results

A successful E2E execution should report:

```text
9 passed
```

The regular backend regression suite should report its normal passing tests, with nine E2E tests skipped when no API URL is provided.

---

## 8. Troubleshooting

| Problem | Suggested action |
|---|---|
| Docker is unavailable | Start Docker Desktop and retry |
| Backend does not become healthy | Inspect backend logs using the E2E Compose project |
| PostgreSQL port is occupied | Set a different `E2E_DB_PORT` |
| API port is occupied | Set a different `E2E_API_PORT` |
| Tests cannot connect to backend | Verify the API URL and backend health endpoint |
| Tests fail during detection | Inspect backend and worker logs |
| Stack remains after interruption | Run the E2E-specific `docker compose down -v` command |

To inspect logs while the E2E stack is running:

```bash
docker compose -p security-log-analyzer-e2e -f docker-compose.test.yml logs
```

---

**Phase:** 7.6 — End-to-End Testing
**Test framework:** Pytest
**HTTP client:** HTTPX
**Infrastructure:** Docker Compose, PostgreSQL, FastAPI backend, detection worker