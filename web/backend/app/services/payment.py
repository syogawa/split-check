"""Сборка данных для оплаты доли участника через ГОСТ QR."""

from app.schemas import Participant, PaymentQRResponse, RoomState
from app.services.qr_generator import build_gost_payment_string, generate_qr_base64


def build_payment_data(room: RoomState, participant: Participant) -> PaymentQRResponse:
    """Возвращает сумму долга, ГОСТ-строку, QR и ссылку на перевод из комнаты."""
    gost_payload = build_gost_payment_string(
        payment_details=room.payment_details,
        amount_rub=participant.total_owed,
        purpose=f"Возврат долга от {participant.name} (FairSplit)",
    )
    return PaymentQRResponse(
        total_owed=participant.total_owed,
        gost_payload=gost_payload,
        qr_code_base64=generate_qr_base64(gost_payload),
        payment_url=room.payment_url,
    )
