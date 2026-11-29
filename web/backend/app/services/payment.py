"""Сборка данных для оплаты доли участника через ГОСТ QR."""

from app.schemas import Participant, PaymentQRResponse, RoomState
from app.services.qr_generator import generate_payment_qr


def build_payment_data(room: RoomState, participant: Participant) -> PaymentQRResponse:
    """Возвращает сумму долга, ГОСТ-строку (если задана), QR и ссылку на перевод."""
    gost_payload, qr_base64 = generate_payment_qr(
        payment_details=room.payment_details,
        amount_rub=participant.total_owed,
        payment_url=room.payment_url,
        purpose=f"Возврат долга от {participant.name} (FairSplit)",
    )
    return PaymentQRResponse(
        total_owed=participant.total_owed,
        gost_payload=gost_payload,
        qr_code_base64=qr_base64,
        payment_url=room.payment_url,
    )
