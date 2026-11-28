#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$SCRIPT_DIR/.."
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_DIR"

PG_DUMP_URL="${DATABASE_URL:-postgresql://fairsplit:fairsplit@localhost:5432/fairsplit}"
PG_DUMP_URL="$(printf '%s' "$PG_DUMP_URL" | sed 's/^postgresql+psycopg:\/\//postgresql:\/\//')"

if command -v pg_dump >/dev/null 2>&1; then
  pg_dump "$PG_DUMP_URL" > "$BACKUP_DIR/fairsplit_${TIMESTAMP}.sql"
  echo "[backup] Saved PostgreSQL dump $BACKUP_DIR/fairsplit_${TIMESTAMP}.sql"
else
  echo "[backup] pg_dump not found; skipping database dump."
fi

RECEIPTS_DIR="${RECEIPTS_DIR:-$ROOT_DIR/.local_storage/receipts}"
if [ -d "$RECEIPTS_DIR" ]; then
  tar -czf "$BACKUP_DIR/receipts_${TIMESTAMP}.tar.gz" -C "$RECEIPTS_DIR" .
  echo "[backup] Saved $BACKUP_DIR/receipts_${TIMESTAMP}.tar.gz"
else
  echo "[backup] Receipts directory $RECEIPTS_DIR not found; nothing to archive."
fi
