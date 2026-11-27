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
- **Мобильное приложение на LeCodes (`app/`)** — основной клиент для организатора: создание комнаты, загрузка фото чека и контроль статусов оплаты.
- **Мгновенная гостевая веб-версия (`/r/{code}`)** — друзья открывают ссылку в браузере на любом телефоне без регистрации и установки приложения, отмечают свои блюда и сразу видят свою долю.
- **Оплата по ГОСТ Р 56042-2014 (`ST00012|...`)** — для каждого участника генерируется персональный банковский PNG QR-код с точной суммой в копейках и назначением платежа.

## Ключевые возможности

- **Vision-распознавание чеков (`ocr.py`)** — сжатие фото до `1400px` JPEG (с учётом EXIF-ориентации), обращение к Vision LLM (`google/gemini-2.5-flash` по умолчанию), автоматические ретраи при HTTP `429` и fallback-режим при таймауте внешнего API.
- **Точная математика в копейках (`split.py`)** — расчёт долей `(P * Q) / N` через `Decimal` и целые копейки с распределением остатка от деления по `1` копейке, чтобы сумма долей всегда сходилась с итогом чека.
- **Синхронизация и защита от рассинхрона** — нормализация кода комнаты (`.strip().upper()`), автоматический сброс `is_paid` при изменении выбранных блюд или загрузке нового чека.
- **Zero-infra локальный запуск** — встроенные локальные адаптеры (`STORAGE_BACKEND=local`, `QUEUE_BACKEND=inline`) позволяют запускать весь сервис без поднятия MinIO, Redis или Celery/RQ.

## Архитектура и технологический стек

| Слой | Директория | Технологии | Назначение |
| :--- | :--- | :--- | :--- |
| Мобильный клиент | `app/src/` | LeCodes, TypeScript | Экраны организатора и участников, store, типизированный API-клиент (`/api/v1`) |
| Backend API | `web/backend/app/` | Python 3.12+, FastAPI, Pydantic v2, httpx, Pillow, qrcode | Роуты `/api/v1`, OCR-пайплайн, расчёт долей в копейках, генерация ГОСТ QR |
| Гостевой веб | `web/backend/app/templates/` | HTML5-шаблоны, CSS3, Vanilla JS | Mobile-first страницы `/r/{code}`, `/r/{code}/pay/{id}`, `/r/{code}/success` |
| Инфраструктура | `infra/`, `web/` | Docker, Docker Compose, Nginx, Prometheus, Grafana | Контейнеризация, reverse-proxy и конфигурация мониторинга |

## Структура проекта

```text
split-check/
├── app/
│   ├── README.md                    # Документация мобильного клиента
│   └── src/                         # Клиент LeCodes (TypeScript)
│       ├── api/client.ts            # REST-клиент с базовым URL /api/v1
│       ├── components/              # Карточки позиций и модальное окно QR
│       ├── screens/                 # Экраны Home, Room, Payment
│       ├── store/roomStore.ts       # Управление состоянием комнаты
│       ├── theme/colors.ts          # Палитра и отступы
│       └── utils/format.ts          # Форматирование рублей и нормализация кода
├── web/
│   ├── README.md                    # Инструкция по backend и гостевому вебу
│   ├── docker-compose.yml           # Compose для backend (+ профиль full для MinIO/Redis)
│   └── backend/
│       ├── app/
│       │   ├── api/v1/              # auth.py, health.py, rooms.py, receipts.py, payments.py, webhooks.py
│       │   ├── services/            # ocr.py, split.py, qr_generator.py, s3.py, redis.py
│       │   ├── templates/           # room.html, payment.html, success.html, error.html
│       │   ├── static/              # css/style.css, js/room.js
│       │   ├── config.py            # Настройки через pydantic-settings
│       │   ├── schemas.py           # Pydantic v2 контракты данных
│       │   ├── storage.py           # InMemoryRoomStorage
│       │   └── main.py              # Точка входа FastAPI и гостевые роуты
│       └── scripts/
│           └── seed_demo.py         # Сидер демо-комнаты DEMO
├── infra/
│   ├── nginx/default.conf           # Reverse-proxy конфигурация
│   ├── prometheus/prometheus.yml    # Сбор метрик backend:8000
│   └── grafana/                     # Datasources и дашборд api.json
├── scripts/
│   ├── deploy.sh                    # Сборка и запуск через Docker Compose
│   └── backup.sh                    # Архивация .local_storage
├── docs/                            # architecture.md, api.md, demo.md
├── tests/test_flow.py               # Автотесты pytest + TestClient
├── Dockerfile                       # Образ python:3.12-slim для backend
├── requirements.txt                 # Зависимости Python
├── pytest.ini                       # Конфигурация pytest (pythonpath = web/backend)
└── run.sh                           # Быстрый локальный запуск uvicorn
```

## Пошаговый запуск

### 1. Локальный запуск бэкенда

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env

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

### 2. Запуск через Docker Compose

```bash
cp .env.example .env
docker compose -f web/docker-compose.yml up -d --build backend
```
*(Для запуска с внешними MinIO и Redis используйте профиль `full`: `docker compose -f web/docker-compose.yml --profile full up -d --build`.)*

### 3. Подключение мобильного клиента LeCodes

1. В файле `app/src/api/client.ts` базовый адрес API задаётся через переменную окружения `EXPO_PUBLIC_API_URL` (по умолчанию `http://localhost:8000/api/v1`).
2. При тестировании на реальном смартфоне в локальной сети укажите IP-адрес компьютера:
   ```bash
   EXPO_PUBLIC_API_URL=http://<IP_ВАШЕГО_ПК>:8000/api/v1
   ```
3. Для демонстрации без создания новой комнаты введите код **`DEMO`** в `joinExistingRoom("DEMO")` на экране входа.

## Сценарий демонстрации для жюри (Demo Flow)

1. **Старт комнаты:** откройте `http://localhost:8000/r/DEMO` (комната уже содержит 4 позиции из кафе на `2210.00 ₽` и 3 участников: Анна, Борис, Виктор).
2. **Выбор участника:** нажмите на чип **Анна** или введите новое имя в форму и нажмите **Войти**.
3. **Разделение чека:** кликайте по позициям чека — запросы уходят на `POST /api/v1/rooms/DEMO/claim` без перезагрузки страницы, а сумма в нижней панели пересчитывается в реальном времени.
4. **Генерация ГОСТ QR:** нажмите **Оплатить** — откроется `/r/DEMO/pay/{participant_id}` с готовым PNG QR-кодом формата `ST00012|...` (`GET /api/v1/rooms/DEMO/pay/{participant_id}`).
5. **Подтверждение оплаты:** нажмите **Я оплатил** — статус участника обновится (`POST /api/v1/rooms/DEMO/pay/{participant_id}/confirm`), а интерфейс перейдёт на экран `/r/DEMO/success`.

## Документация

- [Архитектура монорепозитория](docs/architecture.md)
- [Спецификация API v1](docs/api.md)
- [Подробный сценарий демо](docs/demo.md)
- [Инфраструктура и Nginx](infra/README.md)
