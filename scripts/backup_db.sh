#!/usr/bin/env bash
# PostgreSQL Backup Script (POSIX / bash)
# Usage:
#   ./scripts/backup_db.sh          # compressed custom format (.dump)
#   ./scripts/backup_db.sh --sql    # plain SQL format (.sql)
#
# Restore (custom format):
#   docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists < backups/FILE.dump
# Restore (plain SQL):
#   docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" < backups/FILE.sql

set -euo pipefail

ENV_FILE="${ENV_FILE:-.env}"
BACKUP_DIR="${BACKUP_DIR:-backups}"
PLAIN_SQL=false

if [[ "${1:-}" == "--sql" ]]; then
  PLAIN_SQL=true
fi

POSTGRES_DB="qr_hak_takip"
POSTGRES_USER="qr_app"

if [[ -f "$ENV_FILE" ]]; then
  # Read only non-secret DB metadata
  POSTGRES_DB="$(grep -E '^[[:space:]]*POSTGRES_DB=' "$ENV_FILE" | tail -n1 | cut -d= -f2- | tr -d "\"'\r " || echo "qr_hak_takip")"
  POSTGRES_USER="$(grep -E '^[[:space:]]*POSTGRES_USER=' "$ENV_FILE" | tail -n1 | cut -d= -f2- | tr -d "\"'\r " || echo "qr_app")"
fi

mkdir -p "$BACKUP_DIR"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"

if [[ "$PLAIN_SQL" == true ]]; then
  OUT_FILE="${BACKUP_DIR}/${POSTGRES_DB}_${TIMESTAMP}.sql"
  echo "Creating plain SQL backup: ${OUT_FILE}"
  docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-privileges > "$OUT_FILE"
else
  OUT_FILE="${BACKUP_DIR}/${POSTGRES_DB}_${TIMESTAMP}.dump"
  echo "Creating compressed custom-format backup: ${OUT_FILE}"
  docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --compress=9 > "$OUT_FILE"
fi

echo "Backup completed successfully: ${OUT_FILE} ($(wc -c < "$OUT_FILE") bytes)"
