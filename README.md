# SplitBill (FairSplit)

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![TypeScript](https://img.shields.io/badge/LeCodes-TypeScript-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![GOST QR](https://img.shields.io/badge/QR-ГОСТ%20Р%2056042--2014-16A34A)](https://docs.cntd.ru/document/1200110981)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)

Сервис для мгновенного совместного разделения чеков из кафе, ресторанов и магазинов. Создан для хакатона **«lé.codes48»**.

## Проблема и решение

**Проблема:** после совместного ужина приходится вручную переписывать позиции, делить общие блюда, высчитывать копейки и собирать переводы по номеру карты, а друзья не хотят скачивать отдельное приложение ради одного чека.

**Решение (гибридный формат):**
- **Мобильный клиент организатора (`app/`)** — в репозитории реализованы TypeScript-модули API-клиента и view-model для создания комнаты, загрузки чека и оплаты. Полноценный UI, навигация и сборка мобильного приложения пока не реализованы.
- **Мгновенная гостевая веб-версия (`/r/{code}`)** — друзья открывают ссылку в браузере на любом телефоне без регистрации и установки приложения, отмечают свои блюда и сразу видят свою долю.
- **Генерация QR по ГОСТ Р 56042-2014 (`ST00012|...`)** — backend формирует платёжную строку и PNG QR-код из реквизитов получателя. Это не создание платежа в банке и не эквайринг: QR только показывает реквизиты и сумму для перевода в приложении банка.

## Ключевые возможности

- **Vision-распознавание чеков (`ocr.py`)** — сжатие фото до `1400px` JPEG (с учётом EXIF-ориентации), прямое обращение к Vision LLM (`google/gemini-2.5-flash` по умолчанию) без очередей, ретраи при HTTP `429`. При таймауте или ошибке сервис возвращает структурированную ошибку `OCR_FAILED` (`503` для временных сбоев, `422` для нечитаемого чека); мок-позиции в комнату не попадают.
- **Точная математика в копейках (`split.py`)** — расчёт долей `(P * Q) / N` через `Decimal` и целые копейки с распределением остатка от деления по `1` копейке, чтобы сумма долей всегда сходилась с итогом чека. Публичные Pydantic-контракты пока возвращают суммы как `float`.
- **Синхронизация и защита от рассинхрона** — нормализация кода комнаты (`.strip().upper()`), автоматический сброс `is_paid` при изменении выбранных блюд или загрузке нового чека.
- **Постоянное хранение комнат в PostgreSQL** — весь `RoomState` (позиции, claim'ы, статусы оплаты) сохраняется одним JSONB-блобом в таблице `rooms`; схема создаётся миграцией Alembic. In-memory-режим (`STORAGE_BACKEND=memory`) остаётся для тестов.
- **MVP-контракт комнат** — `POST /rooms` создаёт комнату вместе с участником-организатором и возвращает `share_url`; `POST /auth/guest` сразу добавляет гостя; `PUT /rooms/{id}/items` позволяет организатору отредактировать чек.
- **Локальное хранилище чеков** — фото сохраняются на диск в `RECEIPTS_DIR` при любом backend комнат; MinIO, Redis и Celery/RQ не требуются.

### Ограничения текущей реализации

- Мобильный клиент `app/src/` — это API-клиент и view-model-функции, а не готовое приложение с экранами и навигацией.
- QR по ГОСТ формируется локально; создания платежа в банке, СБП-эквайринга и проверки фактического перевода нет.
- Эндпоинты `/confirm` и webhook удалены и возвращают `404`; кнопки «Я оплатил» и статуса «Оплачено» в интерфейсе нет.
- `POST /auth/guest` создаёт участника в комнате без токена/JWT; права на claim не проверяются.
- Если задан `payment_url` (только `http`/`https`), на странице оплаты появляется кнопка «Открыть ссылку на перевод»; иначе показывается ГОСТ-QR. При `total_owed <= 0` вместо QR выводится сообщение, что перевод не требуется. Данные оплаты доступны через `GET /rooms/{id}/pay/{participant_id}`.
- Redis-клиент, S3/presigned URL, WebSocket, JWT/secureStorage, PostHog и продуктовая аналитика в коде отсутствуют. Схема PostgreSQL применяется через `alembic upgrade head`; `run.sh` и compose делают это автоматически перед стартом приложения.
- Prometheus/Grafana-конфиги лежат в `infra/`, но `/metrics` не реализован и сервисы мониторинга не запускаются compose.

## Архитектура и технологический стек

| Слой | Директория | Технологии | Назначение |
| :--- | :--- | :--- | :--- |
| Мобильный клиент | `app/src/` | TypeScript | API-клиент и view-model-заготовки для сценария организатора; полноценный UI/навигация не реализованы |
| Backend API | `web/backend/app/` | Python 3.12+, FastAPI, Pydantic v2, httpx, Pillow, qrcode | Роуты `/api/v1`, OCR-пайплайн, расчёт долей в копейках, генерация ГОСТ QR |
| Гостевой веб | `web/backend/app/templates/` | HTML5-шаблоны, CSS3, Vanilla JS | Mobile-first страницы `/r/{code}`, `/r/{code}/pay/{id}`, `/r/{code}/success` |
| Инфраструктура | `infra/`, `web/` | Docker, Docker Compose, Nginx; конфиги Prometheus/Grafana | Контейнеризация и reverse-proxy. Мониторинг не подключён: backend не отдаёт `/metrics`, Prometheus/Grafana не запускаются compose |

## Структура проекта

```text
split-check/
├── app/
│   ├── README.md                    # Установка и ручной сценарий мобильного клиента
│   ├── App.tsx                      # Точка входа Expo и навигация
│   ├── app.json                     # Конфигурация Expo
│   ├── package.json                 # Запускаемый Expo-проект (SDK 53)
│   └── src/                         # Клиент организатора (TypeScript)
│       ├── api/client.ts            # REST-клиент /api/v1 под актуальный контракт
│       ├── components/              # Редактируемая карточка позиции и модалка QR
│       ├── screens/                 # Экраны Home, Receipt, Items, Payment
│       ├── store/roomStore.ts       # AsyncStorage-сессия и загрузка комнаты
│       ├── theme/colors.ts          # Палитра и отступы
│       └── utils/format.ts          # Форматирование рублей и парсинг сумм
├── web/
│   ├── README.md                    # Инструкция по backend и гостевому вебу
│   ├── docker-compose.yml           # Compose для backend + PostgreSQL; MinIO/Redis удалены
│   └── backend/
│       ├── alembic.ini              # Конфигурация миграций
│       ├── alembic/                 # env.py и миграция 0001_create_rooms
│       ├── app/
│       │   ├── api/v1/              # auth.py, health.py, rooms.py, receipts.py, payments.py
│       │   ├── services/            # ocr.py, split.py, qr_generator.py, payment.py, local_storage.py; s3.py — алиас
│       │   ├── templates/           # room.html, payment.html, success.html, error.html
│       │   ├── static/              # css/style.css, js/room.js
│       │   ├── config.py            # Настройки через pydantic-settings
│       │   ├── schemas.py           # Pydantic v2 контракты данных
│       │   ├── storage.py           # PostgresRoomStorage/InMemoryRoomStorage/SQLiteRoomStorage и роутер
│       │   └── main.py              # Точка входа FastAPI и гостевые роуты
│       └── scripts/
│           └── seed_demo.py         # Сидер демо-комнаты DEMO
├── infra/
│   ├── nginx/default.conf           # Reverse-proxy конфигурация
│   ├── prometheus/prometheus.yml    # Конфиг скрейпинга /metrics (эндпоинт пока не реализован)
│   └── grafana/                     # Datasources и дашборд api.json (не подключены к compose)
├── scripts/
│   ├── deploy.sh                    # Сборка и запуск через Docker Compose
│   └── backup.sh                    # pg_dump PostgreSQL + архив чеков из RECEIPTS_DIR
├── docs/                            # architecture.md, api.md, demo.md
├── tests/                           # test_flow.py, test_storage_postgres.py, test_storage_sqlite.py
├── Dockerfile                       # Образ python:3.12-slim для backend
├── requirements.txt                 # Зависимости Python (psycopg[binary], SQLAlchemy, alembic)
├── pytest.ini                       # Конфигурация pytest (pythonpath = web/backend)
└── run.sh                           # Подъём PostgreSQL, миграции и локальный запуск uvicorn
```

## Быстрый старт

Одной командой (поднимает базу, ждёт готовности, применяет миграции и запускает приложение):

```bash
cp .env.example .env   # только при первом запуске
bash run.sh
```

`run.sh` использует `docker compose -f web/docker-compose.yml up -d postgres`, ждёт готовности через `pg_isready` внутри контейнера (или через `pg_isready -h localhost -p 5432` для локального PostgreSQL), и только после этого выполняет `alembic upgrade head`. При недоступной базе скрипт выводит понятное сообщение вместо traceback. Сервис `postgres` публикует порт `5432:5432`, поэтому хост видит базу на `localhost:5432`.

Те же шаги вручную:

```bash
docker compose -f web/docker-compose.yml up -d postgres
docker compose -f web/docker-compose.yml exec -T postgres pg_isready -U fairsplit -d fairsplit
python -m alembic -c web/backend/alembic.ini upgrade head
uvicorn app.main:app --app-dir web/backend --host 0.0.0.0 --port 8000 --reload
```

Для запуска на хосте `DATABASE_URL` должен указывать на `localhost:5432`. Внутри Docker Compose backend использует имя сервиса `postgres` — оно задано в `web/docker-compose.yml`.

## Пошаговый запуск

### 1. Локальный запуск бэкенда

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env

# Применение схемы (обязательно перед первым запуском)
python -m alembic -c web\backend\alembic.ini upgrade head

# Проверка / пересоздание демо-данных (при старте сервера DEMO создаётся автоматически)
python web\backend\scripts\seed_demo.py

# Запуск сервера
uvicorn app.main:app --app-dir web\backend --host 0.0.0.0 --port 8000 --reload
```

**Linux / macOS / Git Bash:**
```bash
./run.sh
```

После запуска откройте:
- Гостевая демо-комната: `http://localhost:8000/r/DEMO`
- Swagger UI: `http://localhost:8000/docs`
- Healthcheck: `http://localhost:8000/health`

**Запуск автотестов:**
```powershell
pytest -v
```

### Хранение комнат и резервное копирование

Основной backend — PostgreSQL; весь `RoomState` хранится в `rooms.state_json` (JSONB). `create_all` при старте не вызывается, схема применяется миграцией:

```dotenv
STORAGE_BACKEND=postgres
DATABASE_URL=postgresql+psycopg://fairsplit:fairsplit@localhost:5432/fairsplit
RECEIPTS_DIR=.local_storage/receipts
```

```bash
alembic -c web/backend/alembic.ini upgrade head
```

- `STORAGE_BACKEND=postgres` — основной режим; `memory` — in-memory для тестов.
- `STORAGE_BACKEND=sqlite` или `local` — явный локальный режим без PostgreSQL.
- `RECEIPTS_DIR` задаёт каталог для фото чеков и не зависит от `STORAGE_BACKEND`.

Резервная копия БД и чеков:

```bash
DATABASE_URL=postgresql://fairsplit:fairsplit@localhost:5432/fairsplit bash scripts/backup.sh
```

Скрипт создаёт `pg_dump` в `backups/` и архив каталога чеков.

### 2. Запуск через Docker Compose

```bash
cp .env.example .env
docker compose -f web/docker-compose.yml up -d --build
```

Compose поднимает `postgres` с healthcheck и volume `fairsplit_postgres_data`; backend ждёт готовности БД, применяет `alembic upgrade head`, затем запускает uvicorn. Фото чеков пишутся в `/data/receipts` (volume `fairsplit_data`). MinIO и Redis из compose удалены.

```bash
docker compose -f web/docker-compose.yml down
docker compose -f web/docker-compose.yml up -d --build
```

Тест миграции на отдельной БД (если есть локальный PostgreSQL):

```bash
TEST_DATABASE_URL=postgresql://fairsplit:fairsplit@localhost:5432/fairsplit_test pytest -v
```

### 3. Запуск мобильного клиента организатора (Expo)

Приложение в `app/` — запускаемый Expo/React Native проект на TypeScript.

```bash
cd app
npm install
cp .env.example .env
npm start
```

Базовый адрес API задаётся в `.env` через `EXPO_PUBLIC_API_URL` (по умолчанию
`http://localhost:8000/api/v1`). Для Android-эмулятора используйте
`http://10.0.2.2:8000/api/v1`, для реального телефона — `http://<IP_ВАШЕГО_ПК>:8000/api/v1`.

Клиент создаёт комнату, загружает фото чека, редактирует позиции, показывает QR
и позволяет скопировать или отправить `share_url`. Полный ручной сценарий — в
`app/README.md`.

## Сценарий демонстрации для жюри (Demo Flow)

1. **Старт комнаты:** откройте `http://localhost:8000/r/DEMO` (комната уже содержит 4 позиции из кафе на `2210.00 ₽` и 3 участников: Анна, Борис, Виктор).
2. **Выбор участника:** нажмите на чип **Анна** или введите новое имя в форму и нажмите **Войти**.
3. **Разделение чека:** кликайте по позициям чека — запросы уходят на `POST /api/v1/rooms/DEMO/claim` без перезагрузки страницы, а сумма в нижней панели пересчитывается в реальном времени.
4. **Генерация ГОСТ QR:** нажмите **Оплатить** — откроется `/r/DEMO/pay/{participant_id}` с PNG QR-кодом `ST00012|...` (`GET /api/v1/rooms/DEMO/pay/{participant_id}`). Это только генерация QR из реквизитов, без создания платежа в банке.
5. **Перевод без подтверждения:** на странице оплаты показаны сумма, ГОСТ-QR и текст «Перевод по реквизитам. Оплата не подтверждается автоматически». Если у комнаты есть `payment_url`, доступна кнопка **Открыть ссылку на перевод**. Проверка поступления денег backend не выполняется.

## Документация

- [Архитектура монорепозитория](docs/architecture.md)
- [Спецификация API v1](docs/api.md)
- [Подробный сценарий демо](docs/demo.md)
- [Инфраструктура и Nginx](infra/README.md)
