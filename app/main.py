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
from app.services.qr_generator import build_gost_payment_string, generate_qr_base64
from app.services.receipt_parser import parse_receipt_image
from app.storage import (
    InMemoryRoomStorage,
    ItemNotFoundError,
    ParticipantNotFoundError,
    RoomNotFoundError,
)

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
    """Создаёт новую комнату для разделения чека."""
    return storage.create_room(
        owner_name=payload.owner_name,
        payment_details=payload.payment_details,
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
    """Загружает фото чека, распознаёт позиции через Vision API и сохраняет их в комнату."""
    if storage.get_room(room_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Room '{room_id}' not found",
        )

    mime_type = file.content_type or ""
    if not mime_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must be an image (image/*)",
        )

    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    try:
        items = await parse_receipt_image(image_bytes=image_bytes, mime_type=mime_type)
        return storage.save_items(room_id=room_id, items=items)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@app.get(
    "/api/rooms/{room_id}",
    response_model=RoomState,
    tags=["Rooms"],
)
async def get_room(room_id: str) -> RoomState:
    """Возвращает актуальное состояние комнаты с пересчитанными долями участников."""
    room = storage.get_room(room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Room '{room_id}' not found",
        )
    return room


@app.post(
    "/api/rooms/{room_id}/claim",
    response_model=RoomState,
    tags=["Rooms"],
)
async def claim_item(room_id: str, payload: ClaimItemRequest) -> RoomState:
    """Отмечает или снимает отметку участника с конкретной позиции чека."""
    try:
        return storage.toggle_claim(
            room_id=room_id,
            item_id=payload.item_id,
            participant_id=payload.participant_id,
            participant_name=payload.participant_name,
        )
    except (RoomNotFoundError, ItemNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@app.get(
    "/api/rooms/{room_id}/pay/{participant_id}",
    response_model=PaymentQRResponse,
    tags=["Payments"],
)
async def get_payment_qr(room_id: str, participant_id: str) -> PaymentQRResponse:
    """Рассчитывает итоговую сумму долга участника и генерирует ГОСТ QR-код на оплату."""
    room = storage.get_room(room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Room '{room_id}' not found",
        )

    participant = next(
        (p for p in room.participants if p.id == participant_id),
        None,
    )
    if participant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Participant '{participant_id}' not found in room '{room_id}'",
        )

    if participant.total_owed <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Participant has nothing to pay (total_owed is 0)",
        )

    gost_payload = build_gost_payment_string(
        payment_details=room.payment_details,
        amount_rub=participant.total_owed,
        purpose=f"Возврат долга от {participant.name} (FairSplit)",
    )
    qr_code_base64 = generate_qr_base64(gost_payload)

    return PaymentQRResponse(
        room_id=room.room_id,
        participant_id=participant.id,
        participant_name=participant.name,
        amount=participant.total_owed,
        gost_payload=gost_payload,
        qr_code_base64=qr_code_base64,
        is_paid=participant.is_paid,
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
    """Подтверждает оплату доли участником."""
    try:
        storage.mark_paid(room_id=room_id, participant_id=participant_id)
    except (RoomNotFoundError, ParticipantNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return ConfirmPaymentResponse(
        room_id=room_id,
        participant_id=participant_id,
        is_paid=True,
        message="Оплата подтверждена",
    )
