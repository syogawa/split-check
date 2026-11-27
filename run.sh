#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

export STORAGE_BACKEND="${STORAGE_BACKEND:-local}"
export QUEUE_BACKEND="${QUEUE_BACKEND:-inline}"

PYTHON_BIN="python"
if [ -x ".venv/bin/python" ]; then
  PYTHON_BIN=".venv/bin/python"
elif [ -x ".venv/Scripts/python.exe" ]; then
  PYTHON_BIN=".venv/Scripts/python.exe"
fi

exec "$PYTHON_BIN" -m uvicorn app.main:app --app-dir web/backend --host "${APP_HOST:-0.0.0.0}" --port "${APP_PORT:-8000}" --reload
