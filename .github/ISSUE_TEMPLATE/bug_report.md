---
name: Bug report
about: Something is broken
labels: ["bug", "triage"]
---

## What happened

<!-- One paragraph. What did you do, what did you expect, what happened instead. -->

## Environment

- Deployment: [ ] Self-hosted Docker Compose  [ ] Cloud (Render/Vercel)  [ ] Local dev
- Backend version: <!-- output of `curl $API/api/v1/health | jq .version` -->
- Frontend version: <!-- package.json version, or "n/a" -->
- Collector version: <!-- `sla-collector --version` or "n/a" -->

## Steps to reproduce

1.
2.
3.

## Expected behavior

## Actual behavior

## Logs / errors

<!--
Paste relevant backend logs (`docker compose logs backend` or Render logs).
NEVER paste: JWT_SECRET_KEY, DATABASE_URL, collector keys, user passwords.
Redact IPs and usernames if sensitive.
-->

## Impact

- [ ] Blocks all use
- [ ] Blocks a critical workflow (ingestion / detection / alerts)
- [ ] Degraded but usable
- [ ] Cosmetic