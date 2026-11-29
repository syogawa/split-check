"""GOST R 56042-2014 payment string builder and QR code generator."""

import base64
from decimal import Decimal
import io
import math

import qrcode
import qrcode.constants

from app.schemas import PaymentDetails, _validated_payment_url
from app.services.split import to_kopecks

DEFAULT_RECIPIENT_NAME = "Получатель"
DEFAULT_BANK_NAME = "Банк получателя"
DEFAULT_PURPOSE = "Возврат долга по чеку (FairSplit)"


def _sanitize_gost_value(value: str) -> str:
    """Очищает значение поля от разделителя `|` и переносов строк."""
    return value.replace("|", " ").replace("\r", " ").replace("\n", " ").strip()


def build_gost_payment_string(
    payment_details: PaymentDetails,
    amount_rub: float,
    purpose: str | None = None,
) -> str:
    """Формирует платёжную строку стандарта ГОСТ Р 56042-2014."""
    if math.isnan(amount_rub) or math.isinf(amount_rub) or amount_rub < 0:
        raise ValueError("Сумма платежа должна быть неотрицательным конечным числом")

    sum_kopecks = to_kopecks(Decimal(str(amount_rub)))

    name = _sanitize_gost_value(payment_details.recipient_name) or DEFAULT_RECIPIENT_NAME
    personal_acc = _sanitize_gost_value(payment_details.personal_acc)
    bank_name = _sanitize_gost_value(payment_details.bank_name) or DEFAULT_BANK_NAME
    bic = _sanitize_gost_value(payment_details.bic)
    corresp_acc = _sanitize_gost_value(payment_details.corresp_acc)

    raw_purpose = purpose if purpose is not None else payment_details.purpose
    resolved_purpose = _sanitize_gost_value(raw_purpose or "") or DEFAULT_PURPOSE

    parts = [
        "ST00012",
        f"Name={name}",
        f"PersonalAcc={personal_acc}",
        f"BankName={bank_name}",
        f"BIC={bic}",
        f"CorrespAcc={corresp_acc}",
        f"Sum={sum_kopecks}",
        f"Purpose={resolved_purpose}",
    ]
    return "|".join(parts)


def generate_qr_base64(payload: str) -> str:
    """Генерирует PNG-изображение QR-кода из строки и возвращает чистую base64-строку."""
    if not payload or not payload.strip():
        raise ValueError("Платёжная строка для генерации QR-кода не может быть пустой")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(payload)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def has_gost_payment_details(payment_details: PaymentDetails | None) -> bool:
    """Проверяет, заполнены ли обязательные ГОСТ-реквизиты получателя."""
    if payment_details is None:
        return False
    return all(
        field.strip()
        for field in (
            payment_details.recipient_name,
            payment_details.personal_acc,
            payment_details.bank_name,
            payment_details.bic,
            payment_details.corresp_acc,
        )
    )


def generate_payment_qr(
    payment_details: PaymentDetails | None,
    amount_rub: float,
    payment_url: str | None = None,
    purpose: str | None = None,
) -> tuple[str, str]:
    """Генерирует платёжный QR-код: из ГОСТ-строки или из безопасного payment_url.

    Возвращает кортеж ``(gost_payload, qr_base64)``. Если ГОСТ-реквизиты не
    заполнены, но задана ссылка ``payment_url``, ``gost_payload`` равен ``""``,
    а в QR-код кодируется сама ссылка ``payment_url``.
    """
    if has_gost_payment_details(payment_details):
        assert payment_details is not None
        gost_payload = build_gost_payment_string(
            payment_details=payment_details,
            amount_rub=amount_rub,
            purpose=purpose,
        )
        return gost_payload, generate_qr_base64(gost_payload)

    safe_url = _validated_payment_url(payment_url)
    if safe_url:
        return "", generate_qr_base64(safe_url)

    raise ValueError(
        "Не заполнены ни ГОСТ-реквизиты, ни ссылка на оплату (payment_url)"
    )
