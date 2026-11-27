#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

echo "[deploy] Building and starting SplitBill backend..."
docker compose -f web/docker-compose.yml up -d --build backend
echo "[deploy] Done. Healthcheck: http://localhost:8000/health"
