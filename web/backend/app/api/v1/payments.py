"""Payment data endpoints: GOST QR and an optional transfer link."""

from fastapi import APIRouter, HTTPException, status

from app.schemas import PaymentQRResponse
from app.services.payment import build_payment_data
from app.storage import storage

router = APIRouter(prefix="/rooms", tags=["Payments"])


@router.get("/{room_id}/pay/{participant_id}", response_model=PaymentQRResponse)
def get_payment_data(room_id: str, participant_id: str) -> PaymentQRResponse:
    """Возвращает сумму долга, ГОСТ-QR и, если задана, ссылку на перевод."""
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

    try:
        return build_payment_data(room, participant)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
