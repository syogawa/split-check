"""Receipt image parsing service via external Vision LLM API (OCR)."""

import asyncio
import base64
import io
import json
import logging
import re
import uuid
from typing import Any

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import ValidationError

from app.config import settings
from app.schemas import ReceiptItem

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Ты — точный парсер кассовых и ресторанных чеков. "
    "Извлеки из изображения все товарные позиции / блюда и верни строго JSON-массив "
    "объектов с полями: "
    '"name" (str — название товара или блюда), '
    '"price" (float — цена за единицу в рублях с учётом скидок по позиции), '
    '"quantity" (int или float — количество, по умолчанию 1). '
    "Игнорируй шапку магазина, адрес, ИНН, ФН, ФД, дату, время, кассира, "
    "строки 'ИТОГО', 'ВСЕГО', 'НДС', 'СДАЧА', 'ОПЛАТА' и любую служебную информацию. "
    "Верни ТОЛЬКО валидный JSON-массив без пояснений и без markdown-обёрток. "
    "Если изображение нечитаемое или не является кассовым чеком, верни пустой массив []."
)

_CODE_FENCE_RE = re.compile(
    r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$",
    re.DOTALL | re.IGNORECASE,
)

_MAX_429_RETRIES = 3
_RETRY_BASE_DELAY_SEC = 0.5


class OcrError(Exception):
    """Ошибка распознавания чека.

    `retryable=True` означает временную неисправность Vision API (таймаут, сеть,
    429/5xx): пользователю можно предложить «Повторить».
    """

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.retryable = retryable


def _compress_image(image_bytes: bytes) -> bytes:
    """Нормализует ориентацию, уменьшает до 1400px по длинной стороне и сжимает в JPEG."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as opened_image:
            img = ImageOps.exif_transpose(opened_image)
            if max(img.size) > 1400:
                img.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
            if img.mode != "RGB":
                img = img.convert("RGB")
            output = io.BytesIO()
            img.save(output, format="JPEG", quality=85, optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Не удалось прочитать изображение") from exc


def _strip_markdown_fences(raw_text: str) -> str:
    """Удаляет markdown-обёртки вида ```json ... ``` вокруг ответа модели."""
    stripped = raw_text.strip()
    match = _CODE_FENCE_RE.match(stripped)
    if match:
        return match.group(1).strip()
    return stripped


def _extract_raw_items(parsed: Any) -> list[dict[str, Any]]:
    """Извлекает список словарей позиций из распарсенного JSON-ответа."""
    if isinstance(parsed, dict):
        if parsed.get("error"):
            raise ValueError(f"Ошибка распознавания чека: {parsed['error']}")
        if "items" in parsed and isinstance(parsed["items"], list):
            parsed = parsed["items"]
        else:
            raise ValueError(
                "Некорректный формат ответа Vision API: ожидался JSON-массив позиций"
            )

    if not isinstance(parsed, list):
        raise TypeError(
            "Некорректный формат ответа Vision API: ожидался JSON-массив позиций"
        )

    if not parsed:
        raise ValueError(
            "Не удалось извлечь позиции: фото нечитаемое, чек пуст или изображение не является чеком"
        )

    return parsed


def _build_receipt_items(raw_items: list[Any]) -> list[ReceiptItem]:
    """Преобразует и валидирует сырые словари позиций в список ReceiptItem."""
    items: list[ReceiptItem] = []
    for index, entry in enumerate(raw_items):
        if not isinstance(entry, dict):
            raise TypeError(
                f"Некорректный элемент #{index + 1} в ответе Vision API: ожидался объект"
            )

        raw_quantity = entry.get("quantity")
        quantity = 1.0 if raw_quantity is None else raw_quantity

        try:
            item = ReceiptItem(
                id=str(uuid.uuid4()),
                name=str(entry["name"]).strip()
                if entry.get("name") is not None
                else "",
                price=entry["price"],
                quantity=quantity,
                claimed_by=[],
            )
        except (KeyError, TypeError, ValueError, ValidationError) as exc:
            raise ValueError(
                f"Некорректные данные позиции #{index + 1} в ответе Vision API: {exc}"
            ) from exc

        items.append(item)

    return items


async def parse_receipt_image(
    image_bytes: bytes,
    mime_type: str,
) -> list[ReceiptItem]:
    """Распознаёт позиции чека через Vision API напрямую, без очередей и моков.

    При HTTP 429 делает ретраи. Любая неудача заканчивается `OcrError`; в состояние
    комнаты попадают только реально распознанные позиции.
    """
    if not image_bytes:
        raise OcrError("Файл изображения пустой", retryable=False)

    normalized_mime = (mime_type or "").strip().lower()
    if not normalized_mime.startswith("image/"):
        raise OcrError(
            f"Неподдерживаемый тип файла '{mime_type}': ожидается изображение (image/*)",
            retryable=False,
        )

    if not settings.llm_api_key:
        raise OcrError(
            "Не задан API-ключ для Vision LLM (LLM_API_KEY)", retryable=False
        )
    if not settings.llm_base_url:
        raise OcrError(
            "Не задан базовый URL для Vision LLM (LLM_BASE_URL)", retryable=False
        )

    try:
        compressed_bytes = await asyncio.to_thread(_compress_image, image_bytes)
    except ValueError as exc:
        raise OcrError(str(exc), retryable=False) from exc

    b64_image = base64.b64encode(compressed_bytes).decode("utf-8")
    image_url = f"data:image/jpeg;base64,{b64_image}"

    endpoint = f"{settings.llm_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Распознай все товарные позиции на этом чеке.",
                    },
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            },
        ],
        "temperature": 0.0,
        "reasoning_effort": "none",
    }

    response: httpx.Response | None = None
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            for attempt in range(_MAX_429_RETRIES + 1):
                response = await client.post(endpoint, headers=headers, json=payload)
                if response.status_code == 429 and attempt < _MAX_429_RETRIES:
                    delay = _RETRY_BASE_DELAY_SEC * (2**attempt)
                    logger.warning(
                        "Vision API returned 429; retrying in %.2fs (attempt %d/%d)",
                        delay,
                        attempt + 1,
                        _MAX_429_RETRIES,
                    )
                    await asyncio.sleep(delay)
                    continue
                response.raise_for_status()
                break
    except httpx.TimeoutException as exc:
        logger.warning("Vision API timed out")
        raise OcrError(
            "Сервис распознавания не ответил вовремя. Повторите попытку или введите позиции вручную.",
            retryable=True,
        ) from exc
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        retryable = status_code == 429 or status_code >= 500
        raise OcrError(
            f"Сервис распознавания вернул ошибку HTTP {status_code}. "
            "Повторите попытку или введите позиции вручную.",
            retryable=retryable,
        ) from exc
    except httpx.RequestError as exc:
        logger.warning("Vision API request failed: %s", exc)
        raise OcrError(
            "Не удалось связаться с сервисом распознавания. "
            "Проверьте соединение и попробуйте снова.",
            retryable=True,
        ) from exc

    assert response is not None

    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise OcrError(
            "Vision API вернул ответ в неожиданном формате",
            retryable=False,
        ) from exc

    if not isinstance(content, str) or not content.strip():
        raise OcrError("Vision API вернул пустой ответ", retryable=False)

    cleaned_content = _strip_markdown_fences(content)
    try:
        parsed_json = json.loads(cleaned_content)
    except json.JSONDecodeError as exc:
        raise OcrError(
            "Не удалось распознать чек: модель вернула некорректный JSON. "
            "Попробуйте другое фото или введите позиции вручную.",
            retryable=False,
        ) from exc

    try:
        raw_items = _extract_raw_items(parsed_json)
        return _build_receipt_items(raw_items)
    except (ValueError, TypeError) as exc:
        raise OcrError(str(exc), retryable=False) from exc
