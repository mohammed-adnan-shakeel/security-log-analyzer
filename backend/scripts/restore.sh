#!/usr/bin/env bash
# Restore a Security Log Analyzer backup.
#
# Usage:
#   ./restore.sh --backup <file> [--target-db <name>] [--yes] [--force-in-place]
#
# Default: restore to a NEW database named <db>_restore_<timestamp>. The
# current DB is not touched. After verification, swap databases manually
# (procedure in docs/OPERATIONS.md).
#
# --force-in-place: drop and recreate objects in the CURRENT database.
# Requires --yes AND --force-in-place. Not recommended — mid-restore failure
# can leave the DB in an inconsistent state.
#
# Exit codes:
#   0  success
#   1  usage / config error
#   2  backup file invalid
#   3  pg_restore failed
#   4  verification failed

set -euo pipefail

BACKUP_FILE=""
TARGET_DB=""
CONFIRMED=0
FORCE_IN_PLACE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backup)
      [[ $# -ge 2 && -n "$2" ]] || { echo "ERROR: --backup requires a value" >&2; exit 1; }
      BACKUP_FILE="$2"; shift 2 ;;

    --target-db)
      [[ $# -ge 2 && -n "$2" ]] || { echo "ERROR: --target-db requires a value" >&2; exit 1; }
      TARGET_DB="$2"; shift 2 ;;

    --yes)             CONFIRMED=1; shift ;;
    --force-in-place)  FORCE_IN_PLACE=1; shift ;;
    -h|--help)
      sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *) echo "Unknown argument: $1" >&2; exit 1 ;;
  esac
done

if [[ -z "$BACKUP_FILE" ]]; then
  echo "ERROR: --backup <file> is required" >&2
  exit 1
fi
if [[ ! -f "$BACKUP_FILE" ]]; then
  echo "ERROR: backup file not found: $BACKUP_FILE" >&2
  exit 1
fi

# --- Archive validation (no DB touch) --------------------------------------
echo "[$(date -u +%FT%TZ)] validating archive: $BACKUP_FILE"
if ! pg_restore --list "$BACKUP_FILE" > /dev/null 2>&1; then
  echo "ERROR: pg_restore --list rejected the archive" >&2
  exit 2
fi

# --- Resolve connection -----------------------------------------------------
if [[ -z "${DATABASE_URL:-}" ]]; then
  echo "ERROR: DATABASE_URL must be set for restore target" >&2
  exit 1
fi
BASE_CONN="${DATABASE_URL/postgresql+asyncpg:/postgresql:}"

# Extract DB name from URL (last path segment, strip query string)
CURRENT_DB="${BASE_CONN##*/}"
CURRENT_DB="${CURRENT_DB%%\?*}"

# --- Determine target DB ----------------------------------------------------
if [[ "$FORCE_IN_PLACE" -eq 1 ]]; then
  if [[ "$CONFIRMED" -ne 1 ]]; then
    echo "ERROR: --force-in-place requires --yes" >&2
    echo "       This will DESTROY all data in '$CURRENT_DB'." >&2
    exit 1
  fi
  echo "WARNING: in-place restore into '$CURRENT_DB' — press Ctrl-C to abort"
  sleep 5
  TARGET_DB="$CURRENT_DB"
  CLEAN_FLAGS=(--clean --if-exists)
else
  if [[ -z "$TARGET_DB" ]]; then
    TIMESTAMP="$(date -u +%Y%m%dT%H%M%S)"
    TARGET_DB="${CURRENT_DB}_restore_${TIMESTAMP}"
  fi

  if ! [[ "$TARGET_DB" =~ ^[A-Za-z_][A-Za-z0-9_]{0,62}$ ]]; then
    echo "ERROR: invalid target database name; use 1-63 letters, numbers, or underscores, starting with a letter or underscore." >&2
    exit 1
  fi

  echo "[$(date -u +%FT%TZ)] restoring into NEW database: $TARGET_DB"
  CLEAN_FLAGS=()

  # Create target DB if it doesn't exist
  PREFIX="${BASE_CONN%/*}"
  ADMIN_URL="${PREFIX}/postgres"
  if ! EXISTS=$(psql "$ADMIN_URL" -v ON_ERROR_STOP=1 -tAc \
    "SELECT 1 FROM pg_database WHERE datname='$TARGET_DB'"); then
    echo "ERROR: unable to check target database existence; verify PostgreSQL connectivity and permissions." >&2
    exit 1
  fi
  if [[ "$EXISTS" == "1" ]]; then
    echo 'ERROR: target database already exists; choose a fresh --target-db name.' >&2
    exit 2
  fi
  if [[ "$EXISTS" != "1" ]]; then
    echo "[$(date -u +%FT%TZ)] creating database $TARGET_DB"
    psql "$ADMIN_URL" -v ON_ERROR_STOP=1 \
      -c "CREATE DATABASE \"$TARGET_DB\"" > /dev/null
  fi
fi

TARGET_URL="${BASE_CONN%/*}/${TARGET_DB}"

# --- Restore ----------------------------------------------------------------
echo "[$(date -u +%FT%TZ)] running pg_restore"
if ! pg_restore \
    --dbname="$TARGET_URL" \
    --no-owner \
    --no-privileges \
    "${CLEAN_FLAGS[@]}" \
    "$BACKUP_FILE"; then
  echo "ERROR: pg_restore failed" >&2
  exit 3
fi

# --- Verification -----------------------------------------------------------
echo "[$(date -u +%FT%TZ)] verifying restored tables"
FAIL=0
for TABLE in users organizations security_events detection_rules alerts alert_events audit_logs; do
  COUNT=$(psql "$TARGET_URL" -tAc \
    "SELECT count(*) FROM $TABLE" 2>/dev/null || echo "MISSING")
  if [[ "$COUNT" == "MISSING" ]]; then
    echo "  MISSING: $TABLE" >&2
    FAIL=1
  else
    echo "  $TABLE: $COUNT rows"
  fi
done
if [[ "$FAIL" -ne 0 ]]; then
  echo "ERROR: verification failed — one or more core tables missing" >&2
  exit 4
fi

echo "[$(date -u +%FT%TZ)] restore ok target=$TARGET_DB"
echo "TARGET_DB=$TARGET_DB"
