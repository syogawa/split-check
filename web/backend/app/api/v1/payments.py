"""Payment QR generation and confirmation endpoints."""

from fastapi import APIRouter, HTTPException, status

from app.schemas import ConfirmPaymentResponse, PaymentQRResponse
from app.services.qr_generator import build_gost_payment_string, generate_qr_base64
from app.storage import ParticipantNotFoundError, RoomNotFoundError, storage

router = APIRouter(prefix="/rooms", tags=["Payments"])


@router.get("/{room_id}/pay/{participant_id}", response_model=PaymentQRResponse)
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


@router.post(
    "/{room_id}/pay/{participant_id}/confirm",
    response_model=ConfirmPaymentResponse,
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
        room_id=room_id.strip().upper(),
        participant_id=participant_id,
        is_paid=True,
        message="Оплата подтверждена",
    )
