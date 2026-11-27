# SplitBill API v1

Базовый префикс API: `/api/v1`

- `GET /health` и `GET /api/v1/health` — проверка состояния сервиса.
- `POST /api/v1/auth/guest` — создание гостевой сессии участника.
- `POST /api/v1/rooms` — создание комнаты разделения чека.
- `GET /api/v1/rooms/{room_id}` — получение состояния комнаты и долей.
- `POST /api/v1/rooms/{room_id}/receipt` — загрузка фото чека, OCR (`google/gemini-2.5-flash`), ретраи на 429 и fallback при таймауте.
- `POST /api/v1/rooms/{room_id}/claim` — выбор/снятие позиции чека участником.
- `GET /api/v1/rooms/{room_id}/pay/{participant_id}` — расчёт суммы и ГОСТ Р 56042-2014 QR-код.
- `POST /api/v1/rooms/{room_id}/pay/{participant_id}/confirm` — подтверждение оплаты.
- `POST /api/v1/webhooks/payment` — webhook-подтверждение оплаты.

Гостевые веб-страницы:
- `GET /r/{room_id}` — комната выбора позиций.
- `GET /r/{room_id}/pay/{participant_id}` — страница оплаты по QR.
- `GET /r/{room_id}/success` — экран подтверждённой оплаты.
