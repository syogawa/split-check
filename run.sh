#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

export STORAGE_BACKEND="${STORAGE_BACKEND:-postgres}"
export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://fairsplit:fairsplit@localhost:5432/fairsplit}"
export RECEIPTS_DIR="${RECEIPTS_DIR:-.local_storage/receipts}"

# run.sh всегда запускает приложение на хосте, поэтому URL должен идти на
# проброшенный порт localhost. Имя сервиса 'postgres' действует только внутри
# Docker-сети — его использует web/docker-compose.yml для контейнера backend.
if [[ "$DATABASE_URL" == *"@postgres:5432/"* ]]; then
  DATABASE_URL="$(sed 's#@postgres:5432/#@localhost:5432/#' <<<"$DATABASE_URL")"
  echo "DATABASE_URL содержал имя Docker-сервиса 'postgres'; для запуска на хосте используется localhost." >&2
fi
export DATABASE_URL

PYTHON_BIN="python"
if [ -x ".venv/bin/python" ]; then
  PYTHON_BIN=".venv/bin/python"
elif [ -x "venv/bin/python" ]; then
  PYTHON_BIN="venv/bin/python"
elif [ -x ".venv/Scripts/python.exe" ]; then
  PYTHON_BIN=".venv/Scripts/python.exe"
fi

MIGRATION_LOG="$(mktemp)"
trap 'rm -f "$MIGRATION_LOG"' EXIT

DB_USER="${POSTGRES_USER:-fairsplit}"
DB_NAME="${POSTGRES_DB:-fairsplit}"
READINESS_ATTEMPTS="${DB_READINESS_ATTEMPTS:-60}"

fail() {
  echo "Ошибка: $*" >&2
  exit 1
}

wait_for_compose_postgres() {
  local attempt
  for ((attempt = 1; attempt <= READINESS_ATTEMPTS; attempt++)); do
    if docker compose -f web/docker-compose.yml exec -T postgres \
      pg_isready -U "$DB_USER" -d "$DB_NAME" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  return 1
}

wait_for_local_postgres() {
  local attempt
  for ((attempt = 1; attempt <= READINESS_ATTEMPTS; attempt++)); do
    if pg_isready -h localhost -p 5432 >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  return 1
}

ensure_postgres() {
  local use_compose=false
  if command -v docker >/dev/null 2>&1 \
    && docker compose version >/dev/null 2>&1 \
    && docker info >/dev/null 2>&1 \
    && [ -f web/docker-compose.yml ]; then
    use_compose=true
  fi

  if [ "$use_compose" = true ]; then
    echo "Поднимаем PostgreSQL через Docker Compose..."
    if ! docker compose -f web/docker-compose.yml up -d postgres; then
      fail "не удалось поднять сервис postgres. Проверьте, что Docker запущен, и повторите 'bash run.sh'."
    fi
    if ! wait_for_compose_postgres; then
      fail "сервис postgres не стал готовым за ${READINESS_ATTEMPTS} попыток. Подробности: docker compose -f web/docker-compose.yml logs postgres"
    fi
    echo "PostgreSQL готов (pg_isready внутри контейнера postgres)."
    return
  fi

  if ! command -v pg_isready >/dev/null 2>&1; then
    fail "Docker недоступен, а утилита pg_isready не найдена. Установите postgresql-client или запустите Docker."
  fi
  if ! wait_for_local_postgres; then
    fail "локальный PostgreSQL на localhost:5432 недоступен. Запустите его (например, 'sudo systemctl start postgresql' в Linux или 'brew services start postgresql' в macOS) и повторите 'bash run.sh'."
  fi
  echo "Локальный PostgreSQL доступен (pg_isready -h localhost -p 5432)."
}

run_migrations() {
  if "$PYTHON_BIN" -m alembic -c web/backend/alembic.ini upgrade head \
    >"$MIGRATION_LOG" 2>&1; then
    echo "Миграции Alembic применены."
    return
  fi

  echo "Ошибка: не удалось применить миграции Alembic к PostgreSQL." >&2
  echo "Убедитесь, что база запущена и доступна по DATABASE_URL, затем повторите 'bash run.sh'." >&2
  grep -E '^(sqlalchemy\.|psycopg\.|[A-Za-z_][A-Za-z0-9_.]*(Error|Exception):|E   )' \
    "$MIGRATION_LOG" | tail -n 3 >&2 || true
  exit 1
}

case "$STORAGE_BACKEND" in
  postgres | postgresql)
    ensure_postgres
    run_migrations
    ;;
esac

exec "$PYTHON_BIN" -m uvicorn app.main:app --app-dir web/backend \
  --host "${APP_HOST:-0.0.0.0}" --port "${APP_PORT:-8000}" --reload
