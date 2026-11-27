"""GOST R 56042-2014 payment string builder and QR code generator."""

import base64
import io
import math

import qrcode
import qrcode.constants

from app.schemas import PaymentDetails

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
    """Формирует платёжную строку стандарта ГОСТ Р 56042-2014.

    Формат строки:
        ``ST00012|Name=...|PersonalAcc=...|BankName=...|BIC=...|CorrespAcc=...|Sum=...|Purpose=...``

    Где:
        - ``ST00012`` — префикс формата (ST0001 + кодировка ``2`` = UTF-8).
        - ``Name`` — ФИО / наименование получателя (``payment_details.recipient_name``).
        - ``PersonalAcc`` — расчётный / лицевой счёт получателя.
        - ``BankName`` — наименование банка получателя.
        - ``BIC`` — БИК банка получателя.
        - ``CorrespAcc`` — корреспондентский счёт банка.
        - ``Sum`` — сумма платежа в копейках (целое число: ``int(round(amount_rub * 100))``).
        - ``Purpose`` — назначение платежа.

    Args:
        payment_details: Платёжные реквизиты получателя.
        amount_rub: Сумма перевода в рублях (неотрицательное число).
        purpose: Назначение платежа (если не задано, берётся из ``payment_details.purpose``
            или используется значение по умолчанию).

    Returns:
        Готовая строка для кодирования в QR-код по ГОСТ Р 56042-2014.

    Raises:
        ValueError: Если сумма отрицательная или не является конечным числом.
    """
    if math.isnan(amount_rub) or math.isinf(amount_rub) or amount_rub < 0:
        raise ValueError("Сумма платежа должна быть неотрицательным конечным числом")

    sum_kopecks = int(round(amount_rub * 100))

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
    """Генерирует PNG-изображение QR-кода из строки и возвращает чистую base64-строку.

    Возвращаемая строка НЕ содержит префикс ``data:image/png;base64,`` — только
    содержимое PNG в кодировке UTF-8 base64.

    Args:
        payload: Текстовая нагрузка (например, строка ГОСТ Р 56042-2014).

    Returns:
        Чистая base64-строка PNG-изображения (без префикса ``data:image/png;base64,``).

    Raises:
        ValueError: Если передана пустая строка.
    """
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
