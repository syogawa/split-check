"""Pydantic v2 data contracts for the FairSplit / SplitBill API."""

from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

_ALLOWED_PAYMENT_URL_SCHEMES = frozenset({"http", "https"})


def _validated_payment_url(value: str | None) -> str | None:
    """Пропускает только http/https URL, отклоняя javascript: и другие схемы."""
    if value is None:
        return None
    candidate = value.strip()
    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in _ALLOWED_PAYMENT_URL_SCHEMES or not parsed.netloc:
        raise ValueError("payment_url должен быть корректным http:// или https:// URL")
    return candidate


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
    payment_details: PaymentDetails | None = Field(
        default=None,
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
    payment_url: str | None = Field(
        default=None,
        description="Необязательная ссылка на перевод; если задана, гость может открыть её вместо QR",
        examples=["https://pay.example.com/transfer/abc123"],
    )

    @field_validator("payment_url")
    @classmethod
    def _check_payment_url(cls, value: str | None) -> str | None:
        return _validated_payment_url(value)


class CreateRoomRequest(BaseModel):
    """Запрос на создание новой комнаты."""

    owner_name: str = Field(
        ...,
        min_length=1,
        description="Имя организатора (владельца чека)",
        examples=["Алексей"],
    )
    payment_details: PaymentDetails | None = Field(
        default=None,
        description="Реквизиты для приёма переводов от участников",
    )
    payment_url: str | None = Field(
        default=None,
        description="Необязательная ссылка на перевод для гостей комнаты",
        examples=["https://pay.example.com/transfer/abc123"],
    )

    @field_validator("payment_url")
    @classmethod
    def _check_payment_url(cls, value: str | None) -> str | None:
        return _validated_payment_url(value)


class CreateRoomResponse(BaseModel):
    """Ответ на создание комнаты с организатором и гостевой ссылкой."""

    room_id: str = Field(..., description="Код созданной комнаты")
    owner_participant_id: str = Field(
        ...,
        description="ID участника-организатора, созданного вместе с комнатой",
    )
    owner_token: str = Field(
        ...,
        description="Секретный токен организатора для управления чеком (передаётся в X-Owner-Token)",
    )
    share_url: str = Field(
        ...,
        description="Публичная ссылка на гостевую страницу комнаты",
        examples=["https://fairsplit.example/r/ABC234"],
    )


class UpdatePaymentRequest(BaseModel):
    """Запрос на обновление платёжных реквизитов комнаты организатором."""

    payment_details: PaymentDetails | None = Field(
        default=None,
        description="ГОСТ-реквизиты для автоподстановки суммы",
    )
    payment_url: str | None = Field(
        default=None,
        description="Необязательная ссылка на перевод для гостей комнаты",
        examples=["https://pay.example.com/transfer/abc123"],
    )

    @field_validator("payment_url")
    @classmethod
    def _check_payment_url(cls, value: str | None) -> str | None:
        return _validated_payment_url(value)


class UpdateItemsRequest(BaseModel):
    """Запрос на замену всех позиций чека организатором."""

    owner_participant_id: str | None = Field(
        default=None,
        description="Устаревшее поле; авторизация выполняется по заголовку X-Owner-Token",
    )
    items: list[ReceiptItem] = Field(
        ...,
        description="Полный список позиций чека, который заменяет текущий",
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
    """Данные для оплаты долга: сумма, ГОСТ-QR и необязательная ссылка на перевод."""

    total_owed: float = Field(..., ge=0, description="Итоговая сумма долга в рублях")
    gost_payload: str = Field(
        ...,
        description="Сформированная платёжная строка формата ST00012|...",
    )
    qr_code_base64: str = Field(
        ...,
        description="PNG-изображение QR-кода, закодированное в base64",
    )
    payment_url: str | None = Field(
        default=None,
        description="Ссылка на перевод, если организатор её задал",
    )


class HealthResponse(BaseModel):
    """Ответ health-check эндпоинта."""

    status: str = Field(default="ok", description="Состояние сервиса")
    service: str = Field(default="FairSplit", description="Название сервиса")


class OcrErrorDetail(BaseModel):
    """Структурированная ошибка распознавания чека в теле `detail` ответа."""

    code: Literal["OCR_FAILED"] = "OCR_FAILED"
    message: str = Field(..., description="Понятное пользователю объяснение ошибки")
    retryable: bool = Field(
        default=False,
        description="Можно ли повторить загрузку того же фото",
    )


class GuestAuthRequest(BaseModel):
    """Запрос на создание гостевого участника в комнате."""

    room_id: str = Field(
        ..., min_length=1, description="Код комнаты, в которую входит гость"
    )
    name: str = Field(..., min_length=1, description="Отображаемое имя пользователя")


class GuestAuthResponse(BaseModel):
    """Ответ с созданным участником комнаты."""

    participant_id: str = Field(..., description="ID созданного участника")
    name: str = Field(..., description="Отображаемое имя")
