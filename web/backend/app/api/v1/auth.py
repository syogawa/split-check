"""Guest participant creation endpoint."""

from fastapi import APIRouter, HTTPException, status

from app.schemas import GuestAuthRequest, GuestAuthResponse
from app.storage import RoomNotFoundError, storage

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/guest", response_model=GuestAuthResponse)
async def create_guest_participant(payload: GuestAuthRequest) -> GuestAuthResponse:
    """Создаёт участника в комнате сразу, до первого выбора позиции."""
    try:
        participant = storage.add_participant(payload.room_id, payload.name)
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return GuestAuthResponse(participant_id=participant.id, name=participant.name)
