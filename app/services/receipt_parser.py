"""Receipt image parsing service via external Vision LLM API."""

import base64
import io
import json
import re
import uuid
from typing import Any

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import ValidationError

from app.config import settings
from app.schemas import ReceiptItem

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
        if "error" in parsed and parsed["error"]:
            raise ValueError(f"Ошибка распознавания чека: {parsed['error']}")
        if "items" in parsed and isinstance(parsed["items"], list):
            parsed = parsed["items"]
        else:
            raise ValueError(
                "Некорректный формат ответа Vision API: ожидался JSON-массив позиций"
            )

    if not isinstance(parsed, list):
        raise ValueError(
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
            raise ValueError(
                f"Некорректный элемент #{index + 1} в ответе Vision API: ожидался объект"
            )

        raw_quantity = entry.get("quantity")
        quantity = 1.0 if raw_quantity is None else raw_quantity

        try:
            item = ReceiptItem(
                id=str(uuid.uuid4()),
                name=str(entry["name"]).strip() if entry.get("name") is not None else "",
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


async def parse_receipt_image(
    image_bytes: bytes,
    mime_type: str,
) -> list[ReceiptItem]:
    """Распознаёт позиции чека с фотографии через OpenAI-совместимое Vision API.

    Args:
        image_bytes: Сырые байты загруженного изображения чека.
        mime_type: MIME-тип изображения (например, ``image/jpeg`` или ``image/png``).

    Returns:
        Список валидированных позиций чека ``list[ReceiptItem]``.

    Raises:
        ValueError: Если входные данные некорректны, фото нечитаемое / не является чеком,
            не заданы настройки LLM или внешний API вернул ошибку.
    """
    if not image_bytes:
        raise ValueError("Файл изображения пустой")

    normalized_mime = (mime_type or "").strip().lower()
    if not normalized_mime.startswith("image/"):
        raise ValueError(
            f"Неподдерживаемый тип файла '{mime_type}': ожидается изображение (image/*)"
        )

    if not settings.llm_api_key:
        raise ValueError("Не задан API-ключ для Vision LLM (LLM_API_KEY)")
    if not settings.llm_base_url:
        raise ValueError("Не задан базовый URL для Vision LLM (LLM_BASE_URL)")

    compressed_bytes = _compress_image(image_bytes)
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
                    {"type": "text", "text": "Распознай все товарные позиции на этом чеке."},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            },
        ],
        "temperature": 0.0,
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(endpoint, headers=headers, json=payload)
            response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise ValueError(
            "Превышено время ожидания ответа от Vision API (30 секунд)"
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise ValueError(
            f"Vision API вернул ошибку HTTP {exc.response.status_code}: {exc.response.text}"
        ) from exc
    except httpx.RequestError as exc:
        raise ValueError(f"Ошибка сети при обращении к Vision API: {exc}") from exc

    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ValueError(
            "Некорректная структура ответа от Vision API"
        ) from exc

    if not isinstance(content, str) or not content.strip():
        raise ValueError("Vision API вернул пустой ответ")

    cleaned_content = _strip_markdown_fences(content)
    try:
        parsed_json = json.loads(cleaned_content)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Не удалось распарсить ответ Vision API как JSON: возможно, фото нечитаемое или это не чек"
        ) from exc

    raw_items = _extract_raw_items(parsed_json)
    return _build_receipt_items(raw_items)
