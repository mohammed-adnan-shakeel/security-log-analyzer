#!/usr/bin/env bash
# One-command E2E runner.
#
# Usage:
#   backend/scripts/run_e2e.sh          # spin up, test, tear down
#   backend/scripts/run_e2e.sh --keep   # spin up, test, keep stack running
#
# Environment:
#   E2E_API_PORT   (default 58000)  host port for backend
#   E2E_DB_PORT    (default 55433)  host port for postgres

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
BACKEND_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

COMPOSE_FILE="$REPO_ROOT/docker-compose.test.yml"
COMPOSE_PROJECT_NAME="security-log-analyzer-e2e"

if [[ ! -f "$COMPOSE_FILE" ]]; then
  echo "ERROR: $COMPOSE_FILE not found" >&2
  exit 1
fi

API_PORT="${E2E_API_PORT:-58000}"
API_URL="http://localhost:${API_PORT}"
KEEP_STACK=false

if [[ "${1:-}" == "--keep" ]]; then
  KEEP_STACK=true
fi

cleanup() {
  local exit_code=$?

  trap - EXIT INT TERM

  if [[ "$KEEP_STACK" == true ]]; then
    echo "[e2e] --keep specified; stack remains up"
    echo "     API: $API_URL"
    echo "     Stop with: docker compose -p $COMPOSE_PROJECT_NAME -f $COMPOSE_FILE down -v"
  else
    echo "[e2e] tearing down stack"
    docker compose -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" down -v > /dev/null 2>&1 || true
  fi

  exit "$exit_code"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# --- Bring up stack --------------------------------------------------------
echo "[e2e] starting stack"
docker compose -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" up -d --build

# --- Wait for backend readiness --------------------------------------------
echo "[e2e] waiting for backend at $API_URL"

for i in $(seq 1 90); do
  if python "$BACKEND_DIR/scripts/verify_health.py" \
       --api-url "$API_URL" > /dev/null 2>&1; then
    echo "[e2e] backend ready after ${i}s"
    break
  fi

  if [[ "$i" -eq 90 ]]; then
    echo "[e2e] ERROR: backend not ready after 90s" >&2
    docker compose -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" logs backend >&2
    exit 1
  fi

  sleep 1
done

# --- Run E2E ---------------------------------------------------------------
echo "[e2e] running pytest tests/e2e"

set +e
(cd "$BACKEND_DIR" && pytest tests/e2e/ --api-url="$API_URL" -v)
RC=$?
set -e

exit "$RC"