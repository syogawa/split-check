"""Room management and item claiming endpoints."""

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status

from app.config import settings
from app.schemas import (
    ClaimItemRequest,
    CreateRoomRequest,
    CreateRoomResponse,
    RoomState,
    UpdateItemsRequest,
    UpdatePaymentRequest,
)
from app.storage import (
    ItemNotFoundError,
    OwnerOnlyError,
    RoomNotFoundError,
    storage,
)

router = APIRouter(prefix="/rooms", tags=["Rooms"])


@router.post(
    "",
    response_model=CreateRoomResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_room(payload: CreateRoomRequest) -> CreateRoomResponse:
    """Создаёт комнату, участника-организатора и публичную ссылку на неё."""
    room = storage.create_room(
        owner_name=payload.owner_name,
        payment_details=payload.payment_details,
        payment_url=payload.payment_url,
    )
    owner_participant_id = room.participants[0].id
    owner_token = storage.get_owner_token(room.room_id)
    assert owner_token is not None
    return CreateRoomResponse(
        room_id=room.room_id,
        owner_participant_id=owner_participant_id,
        owner_token=owner_token,
        share_url=f"{settings.public_base_url.rstrip('/')}/r/{room.room_id}",
    )


@router.get("/{room_id}", response_model=RoomState)
def get_room(room_id: str) -> RoomState:
    """Возвращает актуальное состояние комнаты с пересчитанными долями участников."""
    room = storage.get_room(room_id)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Room '{room_id}' not found",
        )
    return room


@router.put("/{room_id}/items", response_model=RoomState)
def update_items(
    room_id: str,
    payload: UpdateItemsRequest,
    x_owner_token: Annotated[str | None, Header(alias="X-Owner-Token")] = None,
) -> RoomState:
    """Заменяет позиции чека: доступно только организатору комнаты."""
    try:
        return storage.replace_items(
            room_id=room_id,
            owner_token=x_owner_token,
            items=payload.items,
        )
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except OwnerOnlyError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc


@router.put("/{room_id}/payment", response_model=RoomState)
def update_payment_details(
    room_id: str,
    payload: UpdatePaymentRequest,
    x_owner_token: Annotated[str | None, Header(alias="X-Owner-Token")] = None,
) -> RoomState:
    """Обновляет реквизиты оплаты (ссылку и/или ГОСТ-реквизиты): доступно только организатору."""
    try:
        return storage.update_payment(
            room_id=room_id,
            owner_token=x_owner_token,
            payment_details=payload.payment_details,
            payment_url=payload.payment_url,
        )
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except OwnerOnlyError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc


@router.post("/{room_id}/claim", response_model=RoomState)
def claim_item(room_id: str, payload: ClaimItemRequest) -> RoomState:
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
