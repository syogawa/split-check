#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$SCRIPT_DIR/.."
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_DIR"

if [ -d "$ROOT_DIR/.local_storage" ]; then
  tar -czf "$BACKUP_DIR/local_storage_${TIMESTAMP}.tar.gz" -C "$ROOT_DIR" .local_storage
  echo "[backup] Saved $BACKUP_DIR/local_storage_${TIMESTAMP}.tar.gz"
else
  echo "[backup] .local_storage directory not found; nothing to archive."
fi
