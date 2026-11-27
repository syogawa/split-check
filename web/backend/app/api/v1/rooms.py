"""Room management and item claiming endpoints."""

from fastapi import APIRouter, HTTPException, status

from app.schemas import ClaimItemRequest, CreateRoomRequest, RoomState
from app.storage import ItemNotFoundError, RoomNotFoundError, storage

router = APIRouter(prefix="/rooms", tags=["Rooms"])


@router.post(
    "",
    response_model=RoomState,
    status_code=status.HTTP_201_CREATED,
)
async def create_room(payload: CreateRoomRequest) -> RoomState:
    """Создаёт новую комнату для разделения чека."""
    return storage.create_room(
        owner_name=payload.owner_name,
        payment_details=payload.payment_details,
    )


@router.get("/{room_id}", response_model=RoomState)
async def get_room(room_id: str) -> RoomState:
    """Возвращает актуальное состояние комнаты с пересчитанными долями участников."""
    room = storage.get_room(room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Room '{room_id}' not found",
        )
    return room


@router.post("/{room_id}/claim", response_model=RoomState)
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
