# Backend и гостевой веб SplitBill

FastAPI-бэкенд и гостевой веб-интерфейс находятся в `web/backend/`.

## Локальный запуск

```powershell
# Из корня репозитория
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir web\backend --host 0.0.0.0 --port 8000 --reload
```

## Запуск через Docker Compose

```bash
docker compose -f web/docker-compose.yml up -d --build backend
```

По умолчанию используются `STORAGE_BACKEND=local` и `QUEUE_BACKEND=inline`, поэтому внешние MinIO и Redis не требуются. После запуска доступна демо-комната `/r/DEMO` и документация `/docs`.
