"""Guest authentication endpoints."""

import uuid

from fastapi import APIRouter

from app.schemas import GuestAuthRequest, GuestAuthResponse

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/guest", response_model=GuestAuthResponse)
async def create_guest_session(payload: GuestAuthRequest) -> GuestAuthResponse:
    """Создаёт лёгкую гостевую сессию для участника комнаты."""
    return GuestAuthResponse(
        participant_id=f"guest-{uuid.uuid4().hex[:8]}",
        name=payload.name.strip(),
    )
