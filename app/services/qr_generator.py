"""GOST R 56042-2014 payment string builder and QR code generator."""

from app.schemas import PaymentDetails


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
        - ``PersonalAcc`` — 20-значный расчётный/лицевой счёт получателя.
        - ``BankName`` — наименование банка получателя.
        - ``BIC`` — 9-значный БИК банка.
        - ``CorrespAcc`` — 20-значный корреспондентский счёт банка.
        - ``Sum`` — сумма платежа **в копейках** (целое число: ``int(round(amount_rub * 100))``).
        - ``Purpose`` — назначение платежа (опционально, например ``"Оплата части чека (FairSplit)"``).

    Args:
        payment_details: Платёжные реквизиты получателя.
        amount_rub: Сумма перевода в рублях.
        purpose: Назначение платежа (если не задано, берётся из ``payment_details.purpose``).

    Returns:
        Готовая строка для кодирования в QR-код по ГОСТ Р 56042-2014.

    TODO:
        1. Проверить, что `amount_rub > 0` (или корректно обработать нулевую сумму).
        2. Перевести `amount_rub` в копейки: `sum_kopecks = int(round(amount_rub * 100))`.
        3. Очистить/экранировать символ разделителя `|` в строковых полях
           (например, заменять `|` на пробел, чтобы не ломать парсер банковского приложения).
        4. Собрать список обязательных пар `ключ=значение`:
           `["ST00012", f"Name={...}", f"PersonalAcc={...}", f"BankName={...}",
             f"BIC={...}", f"CorrespAcc={...}", f"Sum={sum_kopecks}"]`.
        5. Если задан `purpose` (или `payment_details.purpose`), добавить `f"Purpose={...}"`.
        6. Объединить через `"|".join(parts)` и вернуть итоговую строку.
    """
    raise NotImplementedError("TODO: Implement build_gost_payment_string")


def generate_qr_base64(payload: str) -> str:
    """Генерирует PNG-изображение QR-кода из строки и возвращает его в формате base64.

    Args:
        payload: Текстовая нагрузка (например, строка ГОСТ Р 56042-2014).

    Returns:
        Base64-строка PNG-изображения (без префикса или с ``data:image/png;base64,`` —
        согласовать формат с фронтендом LeCodes).

    TODO:
        1. Импортировать `io`, `base64`, `qrcode` (и при необходимости `qrcode.constants`).
        2. Создать объект QR-кода:
           ```python
           qr = qrcode.QRCode(
               version=None,
               error_correction=qrcode.constants.ERROR_CORRECT_M,
               box_size=10,
               border=4,
           )
           qr.add_data(payload)
           qr.make(fit=True)
           ```
        3. Сгенерировать изображение через Pillow:
           `img = qr.make_image(fill_color="black", back_color="white")`.
        4. Сохранить изображение в буфер памяти:
           ```python
           buffer = io.BytesIO()
           img.save(buffer, format="PNG")
           encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")
           ```
        5. Вернуть `encoded` (или `f"data:image/png;base64,{encoded}"`).
    """
    raise NotImplementedError("TODO: Implement generate_qr_base64")
