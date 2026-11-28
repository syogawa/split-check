# FairSplit — правила проекта

## Что это
Сервис разделения чеков: FastAPI backend, гостевая веб-версия,
мобильный клиент LeCodes. Деньги считаются в копейках.

## Стек
- Python 3.12+, FastAPI, Pydantic v2, httpx, qrcode[pil]
- pytest + fastapi.testclient.TestClient
- Docker Compose, Nginx

## Команды
- Запуск: `./run.sh`
- Тесты: `pytest -v`
- Один тест: `pytest tests/test_flow.py::test_name -v`
- Линтер: `ruff check .`
- Форматирование: `ruff format .`

## Структура
- `web/backend/app/main.py` — точка входа FastAPI
- `web/backend/app/api/v1/` — роуты: auth, rooms, receipts, payments
- `web/backend/app/services/` — ocr, split, qr_generator, s3, redis
- `web/backend/app/schemas.py` — Pydantic-контракты
- `web/backend/app/storage.py` — InMemoryRoomStorage
- `web/backend/app/templates/` — гостевые HTML-страницы
- `app/src/screens/` — экраны LeCodes
- `tests/` — pytest-тесты

## Правила
- Не менять сигнатуры и поля моделей в `app/schemas.py` без явного запроса.
- Новые зависимости добавлять в `requirements.txt` с точными версиями.
- Деньги считать только в целых копейках через Decimal, не через float.
- Новый эндпоинт = роут + Pydantic-схема + тест.
- Не менять существующие тесты, чтобы они проходили. Исправлять код.
- Не трогать файлы вне задачи.
- Не коммитить `.env`, `.local_storage`, `__pycache__`.

## Тесты
- Каждый новый сценарий покрывать тестом в `tests/`.
- Использовать `TestClient`, не поднимать реальный сервер.
- Для OCR и внешних API использовать моки, не реальные запросы.
- Перед завершением задачи запустить `pytest -v` и `ruff check .`.

## Definition of done
- Тесты проходят.
- Линтер без ошибок.
- Новое поведение покрыто тестом.
- Публичный API описан в `docs/api.md`, если он изменился.
- В ответе указаны изменённые файлы и результат тестов.

## Документация
- Архитектура: `docs/architecture.md`
- API: `docs/api.md`
- Демо: `docs/demo.md`

