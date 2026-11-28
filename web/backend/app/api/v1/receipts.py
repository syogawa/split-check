"""Receipt upload and OCR parsing endpoints."""

import asyncio
from typing import Annotated
import uuid

from fastapi import APIRouter, File, Header, HTTPException, UploadFile, status

from app.schemas import OcrErrorDetail, RoomState
from app.services.local_storage import receipt_storage
from app.services.ocr import OcrError, parse_receipt_image
from app.storage import OwnerOnlyError, RoomNotFoundError, storage

router = APIRouter(prefix="/rooms", tags=["Receipts"])

MAX_RECEIPT_SIZE_BYTES = 10 * 1024 * 1024
_READ_CHUNK_SIZE = 64 * 1024
_MIME_EXTENSION_MAP = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def _detect_image_extension(image_bytes: bytes, mime_type: str) -> str:
    """Определяет расширение по magic bytes, с fallback на content_type."""
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if (
        len(image_bytes) >= 12
        and image_bytes[:4] == b"RIFF"
        and image_bytes[8:12] == b"WEBP"
    ):
        return ".webp"
    normalized_mime = mime_type.split(";")[0].strip().lower()
    return _MIME_EXTENSION_MAP.get(normalized_mime, ".jpg")


@router.post("/{room_id}/receipt", response_model=RoomState)
async def upload_receipt(
    room_id: str,
    file: Annotated[UploadFile, File()],
    x_owner_token: Annotated[str | None, Header(alias="X-Owner-Token")] = None,
) -> RoomState:
    """Сохраняет фото чека на диск, распознаёт через OCR и обновляет комнату."""
    room = await asyncio.to_thread(storage.get_room, room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Room '{room_id}' not found",
        )

    try:
        await asyncio.to_thread(storage.verify_owner_token, room.room_id, x_owner_token)
    except OwnerOnlyError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    mime_type = file.content_type or ""
    if not mime_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must be an image (image/*)",
        )

    chunks: list[bytes] = []
    total_size = 0
    while True:
        chunk = await file.read(_READ_CHUNK_SIZE)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > MAX_RECEIPT_SIZE_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Uploaded file exceeds maximum allowed size of 10 MB",
            )
        chunks.append(chunk)

    image_bytes = b"".join(chunks)
    if not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    ext = _detect_image_extension(image_bytes, mime_type)
    storage_key = f"receipts/{room.room_id}/{uuid.uuid4().hex}{ext}"
    await asyncio.to_thread(receipt_storage.upload_bytes, storage_key, image_bytes)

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
        return await asyncio.to_thread(
            storage.save_items, room_id=room.room_id, items=items
        )
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
