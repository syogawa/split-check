"""Pydantic v2 data contracts for the FairSplit / SplitBill API."""

from pydantic import BaseModel, Field


class PaymentDetails(BaseModel):
    """Реквизиты получателя оплаты для формирования QR-кода по ГОСТ Р 56042-2014."""

    recipient_name: str = Field(
        ...,
        min_length=1,
        description="ФИО или наименование получателя платежа (поле Name в ГОСТ)",
        examples=["Иван Иванович И."],
    )
    personal_acc: str = Field(
        ...,
        min_length=1,
        description="Расчётный / лицевой счёт получателя (20 цифр, поле PersonalAcc в ГОСТ)",
        examples=["40817810099910004312"],
    )
    bank_name: str = Field(
        ...,
        min_length=1,
        description="Наименование банка получателя (поле BankName в ГОСТ)",
        examples=["ПАО Сбербанк"],
    )
    bic: str = Field(
        ...,
        min_length=1,
        description="БИК банка получателя (9 цифр, поле BIC в ГОСТ)",
        examples=["044525225"],
    )
    corresp_acc: str = Field(
        ...,
        min_length=1,
        description="Корреспондентский счёт банка (20 цифр, поле CorrespAcc в ГОСТ)",
        examples=["30101810400000000225"],
    )
    purpose: str | None = Field(
        default="Возврат долга по чеку (FairSplit)",
        description="Назначение платежа по умолчанию (поле Purpose в ГОСТ)",
    )


class ReceiptItem(BaseModel):
    """Позиция из распознанного чека."""

    id: str = Field(..., description="Уникальный идентификатор позиции")
    name: str = Field(..., min_length=1, description="Название блюда или товара")
    price: float = Field(..., ge=0, description="Цена за единицу в рублях")
    quantity: float = Field(default=1.0, gt=0, description="Количество единиц позиции")
    claimed_by: list[str] = Field(
        default_factory=list,
        description="Список participant_id участников, разделивших эту позицию",
    )


class Participant(BaseModel):
    """Участник комнаты разделения чека."""

    id: str = Field(..., description="Уникальный идентификатор участника")
    name: str = Field(..., min_length=1, description="Отображаемое имя участника")
    total_owed: float = Field(
        default=0.0,
        ge=0,
        description="Рассчитанная сумма к оплате в рублях",
    )
    is_paid: bool = Field(
        default=False,
        description="Флаг подтверждения оплаты",
    )


class RoomState(BaseModel):
    """Полное состояние комнаты разделения чека."""

    room_id: str = Field(..., description="Короткий код или UUID комнаты")
    owner_name: str = Field(..., min_length=1, description="Имя создателя комнаты")
    payment_details: PaymentDetails = Field(
        ...,
        description="Платёжные реквизиты создателя комнаты",
    )
    items: list[ReceiptItem] = Field(
        default_factory=list,
        description="Список распознанных позиций чека",
    )
    participants: list[Participant] = Field(
        default_factory=list,
        description="Список участников комнаты и их текущие доли",
    )
    total_amount: float = Field(
        default=0.0,
        ge=0,
        description="Общая сумма чека в рублях",
    )


class CreateRoomRequest(BaseModel):
    """Запрос на создание новой комнаты."""

    owner_name: str = Field(
        ...,
        min_length=1,
        description="Имя организатора (владельца чека)",
        examples=["Алексей"],
    )
    payment_details: PaymentDetails = Field(
        ...,
        description="Реквизиты для приёма переводов от участников",
    )


class ClaimItemRequest(BaseModel):
    """Запрос на отметку или снятие отметки участника с позиции чека."""

    item_id: str = Field(..., min_length=1, description="ID позиции чека")
    participant_id: str = Field(..., min_length=1, description="ID участника")
    participant_name: str | None = Field(
        default=None,
        description="Имя участника (передаётся при первом выборе позиции, если участник новый)",
    )


class PaymentQRResponse(BaseModel):
    """Ответ с рассчитанной суммой долга и платёжным QR-кодом по ГОСТ Р 56042-2014."""

    room_id: str = Field(..., description="ID комнаты")
    participant_id: str = Field(..., description="ID участника")
    participant_name: str = Field(..., description="Имя участника")
    amount: float = Field(..., ge=0, description="Итоговая сумма к оплате в рублях")
    gost_payload: str = Field(
        ...,
        description="Сформированная платёжная строка формата ST00012|...",
    )
    qr_code_base64: str = Field(
        ...,
        description="PNG-изображение QR-кода, закодированное в base64",
    )
    is_paid: bool = Field(
        default=False,
        description="Текущий статус оплаты участника",
    )


class ConfirmPaymentResponse(BaseModel):
    """Ответ после подтверждения оплаты участником."""

    room_id: str = Field(..., description="ID комнаты")
    participant_id: str = Field(..., description="ID участника")
    is_paid: bool = Field(..., description="Обновлённый статус оплаты")
    message: str = Field(..., description="Текстовое подтверждение операции")


class HealthResponse(BaseModel):
    """Ответ health-check эндпоинта."""

    status: str = Field(default="ok", description="Состояние сервиса")
    service: str = Field(default="FairSplit", description="Название сервиса")


class GuestAuthRequest(BaseModel):
    """Запрос на получение гостевой сессии."""

    name: str = Field(..., min_length=1, description="Отображаемое имя пользователя")


class GuestAuthResponse(BaseModel):
    """Ответ с гостевым идентификатором участника."""

    participant_id: str = Field(..., description="Сгенерированный ID участника")
    name: str = Field(..., description="Отображаемое имя")


class PaymentWebhookPayload(BaseModel):
    """Входящий webhook от платёжного провайдера."""

    room_id: str = Field(..., min_length=1, description="Код комнаты")
    participant_id: str = Field(..., min_length=1, description="ID участника")
    status: str = Field(default="paid", description="Статус платежа")
