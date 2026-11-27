# Архитектура монорепозитория SplitBill

```text
splitbill/
├── app/src/                 # Мобильный клиент LeCodes (screens, components, api, store, utils, theme)
├── web/backend/app/         # FastAPI-бэкенд
│   ├── api/v1/              # Версионированные роуты (/api/v1/...)
│   ├── services/            # Бизнес-логика: ocr.py, split.py, qr_generator.py, s3.py, redis.py
│   ├── templates/           # Гостевые HTML-страницы (room.html, payment.html, success.html, error.html)
│   └── static/              # CSS и JS для гостевого веб-интерфейса
├── web/docker-compose.yml   # Локальный и full-профильный Compose
├── infra/                   # Конфигурация Nginx и деплоя
├── docs/                    # Документация архитектуры и API
├── Dockerfile               # Сборка backend-контейнера
└── run.sh                   # Локальный запуск backend без Docker
```
