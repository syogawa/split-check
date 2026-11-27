# Infrastructure

- `nginx/default.conf` — reverse-proxy конфигурация для маршрутизации трафика к FastAPI-бэкенду (`backend:8000`) с лимитом загрузки фото чеков до `20M`.
- Для локального запуска внешние сервисы (MinIO / Redis) не требуются: используются `STORAGE_BACKEND=local` и `QUEUE_BACKEND=inline`.
