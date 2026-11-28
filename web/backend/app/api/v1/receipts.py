"""Receipt upload and OCR parsing endpoints."""

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.schemas import OcrErrorDetail, RoomState
from app.services.local_storage import receipt_storage
from app.services.ocr import OcrError, parse_receipt_image
from app.storage import RoomNotFoundError, storage

router = APIRouter(prefix="/rooms", tags=["Receipts"])


@router.post("/{room_id}/receipt", response_model=RoomState)
async def upload_receipt(
    room_id: str,
    file: Annotated[UploadFile, File()],
) -> RoomState:
    """Сохраняет фото чека на диск, распознаёт через OCR и обновляет комнату."""
    room = storage.get_room(room_id)
    if room is None:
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

    receipt_storage.upload_bytes(
        f"receipts/{room.room_id}/{file.filename or 'receipt.jpg'}",
        image_bytes,
    )

    try:
        items = await parse_receipt_image(
            image_bytes=image_bytes,
            mime_type=mime_type,
        )
    except OcrError as exc:
        detail = OcrErrorDetail(message=exc.message, retryable=exc.retryable)
        status_code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if exc.retryable
            else status.HTTP_422_UNPROCESSABLE_ENTITY
        )
        raise HTTPException(
            status_code=status_code, detail=detail.model_dump()
        ) from exc
    except ValueError as exc:
        # Оставлено для неожиданных ошибок валидации изображения вне OcrError.
        detail = OcrErrorDetail(message=str(exc), retryable=False)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=detail.model_dump(),
        ) from exc

    try:
        return storage.save_items(room_id=room.room_id, items=items)
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
