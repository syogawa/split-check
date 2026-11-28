# Backend и гостевой веб SplitBill

FastAPI-бэкенд и гостевой веб-интерфейс находятся в `web/backend/`.

## Локальный запуск

```powershell
# Из корня репозитория
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir web\backend --host 0.0.0.0 --port 8000 --reload
```

По умолчанию комнаты хранятся в PostgreSQL (`STORAGE_BACKEND=postgres`, `DATABASE_URL`), фото чеков — в `RECEIPTS_DIR` на диске. Redis и MinIO не требуются. Перед первым запуском примените схему:

```bash
alembic -c web/backend/alembic.ini upgrade head
```

## Запуск через Docker Compose

```bash
docker compose -f web/docker-compose.yml up -d --build backend
```

Compose поднимает сервис `postgres` с healthcheck и volume `fairsplit_postgres_data`; backend дожидается БД, выполняет `alembic upgrade head` и запускает uvicorn. Чеки лежат в `/data/receipts` (volume `fairsplit_data`). После запуска доступна демо-комната `/r/DEMO` и документация `/docs`.
