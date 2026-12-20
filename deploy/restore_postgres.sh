#!/usr/bin/env bash
set -euo pipefail

DUMP_FILE="${1:?Usage: restore_postgres.sh <path-to-dump>}"
if [[ ! -f "$DUMP_FILE" ]]; then
  echo "Dump file not found: $DUMP_FILE" >&2
  exit 1
fi

if [[ -f "${DUMP_FILE}.sha256" ]]; then
  (cd "$(dirname "$DUMP_FILE")" && sha256sum --check "$(basename "${DUMP_FILE}.sha256")")
fi

RAW_URL="${DATABASE_URL:?DATABASE_URL required}"
PG_URL="${RAW_URL/postgresql+psycopg:\/\//postgresql:\/\/}"
PG_URL="${PG_URL/postgresql+psycopg2:\/\//postgresql:\/\/}"

pg_restore --clean --if-exists --no-owner --no-privileges --dbname="$PG_URL" "$DUMP_FILE"
echo "Restore complete from: $DUMP_FILE"
