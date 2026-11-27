"""Payment provider webhook endpoints."""

from fastapi import APIRouter, HTTPException, status

from app.schemas import ConfirmPaymentResponse, PaymentWebhookPayload
from app.storage import ParticipantNotFoundError, RoomNotFoundError, storage

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


@router.post("/payment", response_model=ConfirmPaymentResponse)
async def payment_webhook(payload: PaymentWebhookPayload) -> ConfirmPaymentResponse:
    """Принимает callback о статусе оплаты и отмечает участника в комнате."""
    if payload.status.lower() != "paid":
        return ConfirmPaymentResponse(
            room_id=payload.room_id.strip().upper(),
            participant_id=payload.participant_id,
            is_paid=False,
            message=f"Статус '{payload.status}' принят без подтверждения оплаты",
        )

    try:
        storage.mark_paid(
            room_id=payload.room_id,
            participant_id=payload.participant_id,
        )
    except (RoomNotFoundError, ParticipantNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return ConfirmPaymentResponse(
        room_id=payload.room_id.strip().upper(),
        participant_id=payload.participant_id,
        is_paid=True,
        message="Оплата подтверждена через webhook",
    )
