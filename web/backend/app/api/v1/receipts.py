"""Receipt upload and OCR parsing endpoints."""

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.schemas import RoomState
from app.services.ocr import parse_receipt_image
from app.services.redis import redis_queue
from app.services.s3 import s3_storage
from app.storage import RoomNotFoundError, storage

router = APIRouter(prefix="/rooms", tags=["Receipts"])


@router.post("/{room_id}/receipt", response_model=RoomState)
async def upload_receipt(
    room_id: str,
    file: UploadFile = File(...),
) -> RoomState:
    """Загружает фото чека, сохраняет в S3/local, распознаёт через OCR и обновляет комнату."""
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

    s3_storage.upload_bytes(f"receipts/{room.room_id}/{file.filename or 'receipt.jpg'}", image_bytes)

    try:
        items = await redis_queue.enqueue(
            parse_receipt_image,
            image_bytes=image_bytes,
            mime_type=mime_type,
        )
        return storage.save_items(room_id=room.room_id, items=items)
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
