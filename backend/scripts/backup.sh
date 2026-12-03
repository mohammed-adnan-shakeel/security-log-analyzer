#!/usr/bin/env bash
# Backup the Security Log Analyzer PostgreSQL database.
#
# Usage:
#   ./backup.sh [--tier daily|weekly|monthly] [--retain N] [--post-hook CMD] [--dry-run]
#
# Environment (choose one):
#   DATABASE_URL      - postgres URL (asyncpg suffix stripped automatically)
#   OR standard PG vars (PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE)
#
# Exit codes:
#   0  success
#   1  usage / config error
#   2  pg_dump failed
#   3  verification failed
#   4  post-hook failed
#
# Cron example (add to operator's crontab):
#   0 2 * * *   /opt/sla/backend/scripts/backup.sh --tier daily   --retain 7  >> /var/log/sla/backup.log 2>&1
#   0 3 * * 1   /opt/sla/backend/scripts/backup.sh --tier weekly  --retain 4  >> /var/log/sla/backup.log 2>&1
#   0 4 1 * *   /opt/sla/backend/scripts/backup.sh --tier monthly --retain 12 >> /var/log/sla/backup.log 2>&1

set -euo pipefail

# --- Defaults ---------------------------------------------------------------
TIER="daily"
RETAIN=7
POST_HOOK=""
DRY_RUN=0
BACKUP_DIR="${BACKUP_DIR:-./backups}"

# --- Args -------------------------------------------------------------------
while [[ $# -gt 0 ]]; do
  case "$1" in
    --tier)
      [[ $# -ge 2 && -n "$2" ]] || { echo "ERROR: --tier requires a value" >&2; exit 1; }
      TIER="$2"; shift 2 ;;

    --retain)
      [[ $# -ge 2 && -n "$2" ]] || { echo "ERROR: --retain requires a value" >&2; exit 1; }
      RETAIN="$2"; shift 2 ;;

    --post-hook)
      [[ $# -ge 2 && -n "$2" ]] || { echo "ERROR: --post-hook requires a value" >&2; exit 1; }
      POST_HOOK="$2"; shift 2 ;;

    --dry-run)    DRY_RUN=1; shift ;;
    -h|--help)
      sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *) echo "Unknown argument: $1" >&2; exit 1 ;;
  esac
done

case "$TIER" in
  daily|weekly|monthly) ;;
  *) echo "ERROR: --tier must be daily|weekly|monthly" >&2; exit 1 ;;
esac

if ! [[ "$RETAIN" =~ ^[0-9]+$ ]] || [[ "$RETAIN" -lt 1 ]]; then
  echo "ERROR: --retain must be a positive integer" >&2
  exit 1
fi

# --- Resolve connection -----------------------------------------------------
if [[ -n "${DATABASE_URL:-}" ]]; then
  # pg_dump accepts postgresql:// URIs; strip SQLAlchemy's +asyncpg suffix.
  CONN="${DATABASE_URL/postgresql+asyncpg:/postgresql:}"
  PG_ARGS=("$CONN")
else
  # pg_dump falls back to PG* environment variables automatically.
  PG_ARGS=()
fi

# --- Prepare output ---------------------------------------------------------
TIER_DIR="${BACKUP_DIR}/${TIER}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${TIER_DIR}/sla-${TIMESTAMP}.dump"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "DRY-RUN: would write ${OUT_FILE}"
  echo "DRY-RUN: would retain last ${RETAIN} files in ${TIER_DIR}"
  exit 0
fi
mkdir -p "$TIER_DIR"

# --- Dump -------------------------------------------------------------------
echo "[$(date -u +%FT%TZ)] backup start tier=${TIER} target=${OUT_FILE}"
TMP_FILE="${OUT_FILE}.tmp"
if ! pg_dump -Fc --no-owner --no-privileges "${PG_ARGS[@]}" > "$TMP_FILE"; then
  rm -f "$TMP_FILE"
  echo "ERROR: pg_dump failed" >&2
  exit 2
fi

# --- Verify -----------------------------------------------------------------
if [[ ! -s "$TMP_FILE" ]]; then
  rm -f "$TMP_FILE"
  echo "ERROR: pg_dump produced an empty file" >&2
  exit 3
fi

# `pg_restore --list` reads only the archive TOC — no database connection.
if ! pg_restore --list "$TMP_FILE" > /dev/null 2>&1; then
  rm -f "$TMP_FILE"
  echo "ERROR: pg_restore --list rejected the dump — archive is corrupt" >&2
  exit 3
fi

mv "$TMP_FILE" "$OUT_FILE"
SIZE_HUMAN=$(du -h "$OUT_FILE" | cut -f1)
echo "[$(date -u +%FT%TZ)] backup ok size=${SIZE_HUMAN} path=${OUT_FILE}"

# --- Prune ------------------------------------------------------------------
# Keep the ${RETAIN} newest files; delete the rest.
mapfile -t OLD_FILES < <(
  find "$TIER_DIR" -maxdepth 1 -name 'sla-*.dump' -type f -printf '%T@ %p\n' \
    | sort -rn \
    | awk 'NR>'"${RETAIN}"' {print $2}'
)
for f in "${OLD_FILES[@]}"; do
  echo "[$(date -u +%FT%TZ)] prune ${f}"
  rm -f "$f"
done

# --- Post-hook --------------------------------------------------------------
if [[ -n "$POST_HOOK" ]]; then
  RESOLVED="${POST_HOOK//\{\}/${OUT_FILE}}"
  echo "[$(date -u +%FT%TZ)] post-hook: ${RESOLVED}"
  if ! bash -c "$RESOLVED"; then
    echo "ERROR: post-hook failed" >&2
    exit 4
  fi
fi

# --- Output for callers -----------------------------------------------------
echo "$OUT_FILE"
