## What this PR does

<!-- 1–3 sentences. Link the issue if there is one. -->

Closes #

## Type of change

- [ ] Bug fix (non-breaking)
- [ ] New feature (non-breaking)
- [ ] Breaking change (API contract, migration, or config)
- [ ] Refactor / cleanup (no behavior change)
- [ ] Documentation
- [ ] CI / tooling

## Testing

- [ ] Added or updated tests
- [ ] `cd backend && pytest -q` passes
- [ ] `cd backend && pytest tests/acceptance -q` passes
- [ ] `cd frontend && npm run typecheck && npm run build` passes
- [ ] `cd collector && pytest -q` passes (if collector changed)
- [ ] E2E passes (`backend/scripts/run_e2e.sh`) — required if backend behavior changed

## Checklist

- [ ] No hardcoded secrets, credentials, or personal data
- [ ] No `.env` files or `*.dump` backups in the diff
- [ ] Migrations (if any) apply cleanly to both `upgrade head` and `downgrade`
- [ ] Audit coverage maintained (`write_audit` called on new mutating endpoints)
- [ ] Rate limits unaffected (no new auth endpoints without limits)
- [ ] Documentation updated (`docs/` or `README.md`) if user-facing behavior changed
- [ ] CHANGELOG.md updated if this will ship in a release

## Screenshots / logs

<!-- For UI changes or non-trivial log output -->