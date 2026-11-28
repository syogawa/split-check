# Архитектура монорепозитория SplitBill

```text
split-check/
├── app/src/                 # TypeScript API-клиент и view-model-заготовки мобильного клиента
├── web/backend/             # FastAPI-бэкенд
│   ├── app/
│   │   ├── api/v1/          # Версионированные роуты (/api/v1/...)
│   │   ├── services/        # ocr.py, split.py, qr_generator.py, payment.py, local_storage.py; s3.py — алиас
│   │   ├── storage.py       # Комнаты: PostgresRoomStorage / InMemoryRoomStorage / SQLiteRoomStorage
│   │   ├── templates/       # Гостевые HTML-страницы (room.html, payment.html, success.html, error.html)
│   │   └── static/          # CSS и JS для гостевого веб-интерфейса
│   ├── alembic.ini          # Конфигурация миграций PostgreSQL
│   └── alembic/             # env.py + миграция 0001_create_rooms
├── web/docker-compose.yml   # Backend + PostgreSQL (MinIO/Redis удалены)
├── infra/                   # Nginx, конфиги Prometheus/Grafana
├── docs/                    # Документация архитектуры и API
├── Dockerfile               # Сборка backend-контейнера
└── run.sh                   # Локальный запуск backend: alembic upgrade head + uvicorn
```

## Хранение состояния

- `STORAGE_BACKEND=postgres` (по умолчанию) — комнаты хранятся в PostgreSQL. `rooms`: `room_id TEXT PRIMARY KEY`, `state_json JSONB NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`. Весь `RoomState` пишется одним JSONB-блобом; нормализации в таблицы `items`/`participants`/`claims` нет.
- `STORAGE_BACKEND=memory` — in-memory хранилище для тестов.
- `STORAGE_BACKEND=sqlite` или `local` — явный локальный режим без PostgreSQL; SQLite использует WAL, `BEGIN IMMEDIATE` и `busy_timeout`.
- Схема применяется только явно: `alembic -c web/backend/alembic.ini upgrade head`. `create_all` при старте не вызывается.
- Фото чеков сохраняются в `RECEIPTS_DIR` на диске при любом `STORAGE_BACKEND`; `STORAGE_BACKEND` не управляет файловым хранилищем.
- В Docker Compose PostgreSQL хранит данные в `fairsplit_postgres_data`, чеки — в `fairsplit_data` (`/data/receipts`). Оба volume переживают пересоздание контейнера.

## Фактический статус компонентов

| Компонент | Статус | Фактическая реализация / доказательство |
|---|---|---|
| Гостевая веб-страница `/r/{code}` | реализована | `main.py`, `templates/`, `static/js/room.js`, тест `test_guest_web_pages_and_immediate_guest_creation` |
| API `/api/v1` | реализовано | `web/backend/app/api/v1/__init__.py` и роуты `rooms`, `receipts`, `payments`, `auth`, `health` |
| PostgreSQL-хранилище комнат | реализовано | `storage.py`, `alembic/versions/0001_create_rooms.py`, `tests/test_storage_postgres.py` (нужен `TEST_DATABASE_URL`) |
| SQLite-хранилище комнат | реализовано (локальный режим) | `storage.py`, `tests/test_storage_sqlite.py` |
| In-memory режим | реализовано | `storage.py`, `tests/test_storage_sqlite.py` |
| OCR через Vision LLM | реализовано | `services/ocr.py` вызывает Vision API напрямую (без очередей и моков); при ошибке — `OCR_FAILED` (`503`/`422`), тесты OCR в `tests/test_flow.py`, внешние запросы замоканы |
| Расчёт долей в копейках | реализовано | `services/split.py`, тест `test_split_item_among_three_participants_preserves_kopecks` |
| Генерация ГОСТ QR | реализовано | `services/qr_generator.py`, `services/payment.py`, `api/v1/payments.py`, тест `test_generate_gost_qr_payment_data` |
| Мобильный клиент организатора | частично реализован | `app/src/api/client.ts`, `screens/`, `components/`, `store/`: API/view-model-функции без UI, навигации и сборки приложения |
| Гостевая авторизация | частично реализована | `api/v1/auth.py` выдаёт `participant_id`, но не токен и не сессию |
| Подтверждение оплаты | удалено из API и UI | `POST .../confirm` возвращает `404`; кнопки «Я оплатил» и статуса «Оплачено» нет; `is_paid` остаётся в `RoomState` только для совместимости старых данных |
| Webhook платёжного провайдера | удалён | `POST /api/v1/webhooks/payment` возвращает `404`; модуль удалён |
| Внешний S3/MinIO | не реализовано | `services/local_storage.py` пишет чеки на диск в `RECEIPTS_DIR`; `services/s3.py` — совместимый алиас |
| Внешний Redis/очередь | удалён | `services/redis.py` удалён; OCR вызывается напрямую в `receipts.py` |
| Alembic-миграции | реализовано | `alembic.ini`, `alembic/env.py`, одна миграция `0001_create_rooms` |
| JWT/secureStorage | не реализовано | JWT-библиотек нет; гостевой веб хранит `participant_id` в `localStorage` |
| WebSocket | не реализовано | WebSocket-роутов и клиентского кода нет |
| СБП-эквайринг | не реализовано | нет интеграции с банком/СБП, только генерация QR-строки |
| Камера/сканирование QR/deep links | не реализовано | в `app/src` нет камеры, сканера или deep-link-конфигурации; QR только отображается |
| PostHog/аналитика | не реализовано | зависимостей и кода аналитики нет |
| Prometheus/Grafana | не реализовано | конфиги в `infra/`, но `/metrics` отсутствует, сервисы не подключены к compose |
