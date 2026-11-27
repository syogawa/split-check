"""FastAPI application entrypoint for FairSplit backend."""

from fastapi import FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware

from app.schemas import (
    ClaimItemRequest,
    ConfirmPaymentResponse,
    CreateRoomRequest,
    HealthResponse,
    PaymentQRResponse,
    RoomState,
)
from app.storage import InMemoryRoomStorage

app = FastAPI(
    title="FairSplit API",
    version="0.1.0",
    description="Backend API для сервиса совместного разделения чеков и генерации QR-кодов на оплату по ГОСТ Р 56042-2014.",
)

# Разрешаем все origins для удобной интеграции с мобильным клиентом LeCodes на хакатоне
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

storage = InMemoryRoomStorage()


@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check() -> HealthResponse:
    """Проверка работоспособности сервиса."""
    return HealthResponse(status="ok", service="FairSplit")


@app.post(
    "/api/rooms",
    response_model=RoomState,
    status_code=status.HTTP_201_CREATED,
    tags=["Rooms"],
)
async def create_room(payload: CreateRoomRequest) -> RoomState:
    """Создаёт новую комнату для разделения чека.

    TODO:
        1. Вызвать `storage.create_room(owner_name=payload.owner_name,
           payment_details=payload.payment_details)`.
        2. Вернуть созданный `RoomState`.
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="TODO: Implement POST /api/rooms",
    )


@app.post(
    "/api/rooms/{room_id}/receipt",
    response_model=RoomState,
    tags=["Rooms"],
)
async def upload_receipt(
    room_id: str,
    file: UploadFile = File(...),
) -> RoomState:
    """Загружает фото чека, распознаёт позиции через Vision API и сохраняет их в комнату.

    TODO:
        1. Проверить существование комнаты через `storage.get_room(room_id)`;
           если не найдена — вернуть 404 (`HTTPException(status_code=404, ...)`).
        2. Прочитать байты файла: `image_bytes = await file.read()`.
        3. Определить `mime_type = file.content_type or "image/jpeg"` и провалидировать,
           что это изображение (`image/*`) и файл не пустой (иначе 400).
        4. Вызвать `items = await parse_receipt_image(image_bytes=image_bytes, mime_type=mime_type)`
           из `app.services.receipt_parser`.
        5. Сохранить позиции в комнату: `updated_room = storage.save_items(room_id, items)`.
        6. Вернуть `updated_room`.
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="TODO: Implement POST /api/rooms/{room_id}/receipt",
    )


@app.get(
    "/api/rooms/{room_id}",
    response_model=RoomState,
    tags=["Rooms"],
)
async def get_room(room_id: str) -> RoomState:
    """Возвращает актуальное состояние комнаты с пересчитанными долями участников.

    TODO:
        1. Вызвать `room = storage.get_room(room_id)`.
        2. Если `room is None` — вернуть 404.
        3. Убедиться, что доли `total_owed` для всех участников актуальны.
        4. Вернуть `room`.
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="TODO: Implement GET /api/rooms/{room_id}",
    )


@app.post(
    "/api/rooms/{room_id}/claim",
    response_model=RoomState,
    tags=["Rooms"],
)
async def claim_item(room_id: str, payload: ClaimItemRequest) -> RoomState:
    """Отмечает или снимает отметку участника с конкретной позиции чека.

    TODO:
        1. Вызвать `storage.toggle_claim(room_id=room_id, item_id=payload.item_id,
           participant_id=payload.participant_id, participant_name=payload.participant_name)`.
        2. Обработать ошибки отсутствия комнаты (404) или позиции чека (404/400).
        3. Вернуть обновлённый `RoomState` с пересчитанными долями.
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="TODO: Implement POST /api/rooms/{room_id}/claim",
    )


@app.get(
    "/api/rooms/{room_id}/pay/{participant_id}",
    response_model=PaymentQRResponse,
    tags=["Payments"],
)
async def get_payment_qr(room_id: str, participant_id: str) -> PaymentQRResponse:
    """Рассчитывает итоговую сумму долга участника и генерирует ГОСТ QR-код на оплату.

    TODO:
        1. Получить комнату `room = storage.get_room(room_id)` (если нет — 404).
        2. Найти участника `participant` по `participant_id` в `room.participants`
           (если нет — 404).
        3. Проверить, что `participant.total_owed > 0` (если 0 — вернуть 400 с понятным сообщением).
        4. Сформировать платёжную строку ГОСТ Р 56042-2014:
           `gost_payload = build_gost_payment_string(room.payment_details, participant.total_owed)`.
        5. Сгенерировать PNG QR-код в base64:
           `qr_code_base64 = generate_qr_base64(gost_payload)`.
        6. Вернуть `PaymentQRResponse(...)`.
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="TODO: Implement GET /api/rooms/{room_id}/pay/{participant_id}",
    )


@app.post(
    "/api/rooms/{room_id}/pay/{participant_id}/confirm",
    response_model=ConfirmPaymentResponse,
    tags=["Payments"],
)
async def confirm_payment(
    room_id: str,
    participant_id: str,
) -> ConfirmPaymentResponse:
    """Подтверждает оплату доли участником.

    TODO:
        1. Вызвать `room = storage.mark_paid(room_id=room_id, participant_id=participant_id)`.
        2. Обработать ошибки отсутствия комнаты или участника (404).
        3. Вернуть `ConfirmPaymentResponse(room_id=room_id, participant_id=participant_id,
           is_paid=True, message="Оплата подтверждена")`.
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="TODO: Implement POST /api/rooms/{room_id}/pay/{participant_id}/confirm",
    )
