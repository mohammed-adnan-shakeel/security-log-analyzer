# Operations Runbook — Security Log Analyzer V1

**Audience:** Operators, SREs, on-call engineers.
**Scope:** Everything you need to run, back up, restore, monitor, and recover
this application in production.

---

## 1. Health monitoring

### Endpoints

| Endpoint | Purpose | Healthy response |
|---|---|---|
| `GET /api/v1/health` | Liveness — is the process up? | `200 {"status":"ok"}` |
| `GET /api/v1/health/ready` | Readiness — are dependencies reachable? | `200 {"status":"ready","database":"ok"}` |

`/health/ready` performs a live `SELECT 1` against PostgreSQL. If the DB is
unreachable, it returns `200 {"status":"not_ready","database":"error"}` **with
HTTP 200** — this is deliberate so load balancers using status codes route
traffic correctly. Check the body, not just the code.

### Quick check (no dependencies)

```bash
python backend/scripts/verify_health.py --api-url https://sla.example.com
```
---

## 2. Backup Procedures

The backup script creates PostgreSQL custom-format archives using `pg_dump`. It validates each archive before keeping it.
### Backup options

- `--tier`: Select `daily`, `weekly`, or `monthly` backup.
- `--retain`: Number of backup archives to keep for that tier.
- `--dry-run`: Validate the configuration without creating a backup.
- `--post-hook`: Run a command after a successful backup.

The default tier is `daily`, and the default retention is 7 archives.
### Running a backup

From the repository root, use the following commands.

Dry run (does not create an archive):

```powershell
docker run --rm --network security-log-analyzer_default --env-file backend/.env -v "$($PWD.Path):/workspace" -w /workspace/backend postgres:16 bash -lc 'export DATABASE_URL="${DATABASE_URL/localhost/database}"; bash scripts/backup.sh --tier daily --retain 7 --dry-run'
```

Create a daily backup:

```powershell
docker run --rm --network security-log-analyzer_default --env-file backend/.env -v "$($PWD.Path):/workspace" -w /workspace/backend postgres:16 bash -lc 'export DATABASE_URL="${DATABASE_URL/localhost/database}"; bash scripts/backup.sh --tier daily --retain 7'
```

Archives are stored under `backend/backups/<tier>`. Keep this directory out of Git and copy production backups to secure off-site storage.
---

## 3. Restore Procedures

Always restore into a new, uniquely named database when testing recovery. Do not reuse an existing database because the restore script does not automatically clear it.

### Restore command

Use the following command from the repository root, replacing the archive path and target database name with the required values.
```bash
bash backend/scripts/restore.sh \
  --backup ./backend/backups/daily/<backup-file>.dump \
  --target-db sla_restore_test_<unique-suffix>
```

The target database must be new and must not already contain application tables.
### Post-restore verification

After restoration:

1. Confirm the restore script reports `restore ok`.
2. Verify that the seven core tables contain data where expected:
   - `users`
   - `organizations`
   - `security_events`
   - `detection_rules`
   - `alerts`
   - `alert_events`
   - `audit_logs`
3. Run the health-check script against the restored application environment before cutover.

Treat backup archives and database connection strings as sensitive. Never commit them to Git.
---

## 4. Database Failure and Recovery

The `fault_inject.py` script verifies whether the application detects database outages and recovers when database connectivity is restored.

**Warning:** Run fault-injection tests only in development or staging environments with explicit approval. Never run them against production.
### Running a recovery test

From the repository root, run:

```powershell
python backend/scripts/fault_inject.py --api-url http://localhost:8000 --stop-command "docker compose stop database" --start-command "docker compose start database" --timeout 60
```

The script checks readiness before the test, waits for the outage to be detected, restarts the database, and waits for readiness to return.

If recovery fails, check Docker Compose logs and restore database connectivity manually.
---

## 5. Script Verification

Run these checks from the repository root before deployment.

### Shell syntax checks

```powershell
& "C:\Program Files\Git\bin\bash.exe" -n backend/scripts/backup.sh
& "C:\Program Files\Git\bin\bash.exe" -n backend/scripts/restore.sh
```
### Python and automated test checks

Compile the Python operational scripts:

```powershell
python -m py_compile backend/scripts/verify_health.py backend/scripts/fault_inject.py
```

Run the operational script tests:

```powershell
python -m pytest backend/tests/test_ops_scripts.py -v
```

Run the complete backend test suite:

```powershell
python -m pytest backend/tests -v
```

---

## 6. Production Readiness and Security

Before production deployment:

- Store secrets outside source control and rotate any exposed development credentials.
- Use TLS for application traffic and secure database connections.
- Encrypt backups and store copies off-site.
- Define recovery point objective (RPO) and recovery time objective (RTO).
- Monitor application health, database availability, backup success, and disk usage.
- Keep `.env` files and backup archives out of Git.

Review outstanding security and performance work before declaring the system production-ready.
