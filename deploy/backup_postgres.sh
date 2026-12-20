#!/usr/bin/env bash
set -euo pipefail
umask 077

# Compressed PostgreSQL 16 backup with SHA-256 manifest (run on DB host or compose network)
BACKUP_DIR="${BACKUP_DIR:-./backups/postgres}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
TIMESTAMP="$(date -u +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

RAW_URL="${DATABASE_URL:?DATABASE_URL required}"
PG_URL="${RAW_URL/postgresql+psycopg:\/\//postgresql:\/\/}"
PG_URL="${PG_URL/postgresql+psycopg2:\/\//postgresql:\/\/}"

OUT_FILE="${BACKUP_DIR}/cybersleuth_${TIMESTAMP}.dump"
TMP_FILE="${OUT_FILE}.tmp"
trap 'rm -f "$TMP_FILE"' EXIT

pg_dump --format=custom --no-owner --no-privileges --dbname="$PG_URL" --file="$TMP_FILE"
mv "$TMP_FILE" "$OUT_FILE"
(cd "$BACKUP_DIR" && sha256sum "$(basename "$OUT_FILE")" > "$(basename "$OUT_FILE").sha256")

find "$BACKUP_DIR" -type f -name "cybersleuth_*.dump*" -mtime +"$RETENTION_DAYS" -delete
echo "Backup complete: $OUT_FILE"
