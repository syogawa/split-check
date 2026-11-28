# Infrastructure

- `nginx/default.conf` — reverse-proxy конфигурация для маршрутизации трафика к FastAPI-бэкенду (`backend:8000`) с лимитом загрузки фото чеков до `20M`.
- Для локального запуска внешние сервисы (MinIO / Redis) не требуются: комнаты хранятся в PostgreSQL (`STORAGE_BACKEND=postgres`, `DATABASE_URL`), фото чеков — в `RECEIPTS_DIR`, OCR вызывается напрямую без очереди.
- В Docker Compose PostgreSQL использует volume `fairsplit_postgres_data`, а загруженные чеки монтируются в `/data/receipts` через volume `fairsplit_data`. Данные переживают пересоздание контейнеров.
- Схема БД применяется явно: `alembic -c web/backend/alembic.ini upgrade head` (в compose выполняется автоматически перед стартом backend).
