"""Receipt image parsing service via external Vision LLM API."""

from app.schemas import ReceiptItem


async def parse_receipt_image(
    image_bytes: bytes,
    mime_type: str,
) -> list[ReceiptItem]:
    """Распознаёт позиции чека с фотографии через внешнее Vision-API.

    Args:
        image_bytes: Сырые байты загруженного изображения чека.
        mime_type: MIME-тип изображения (например, ``image/jpeg`` или ``image/png``).

    Returns:
        Список валидированных позиций чека ``list[ReceiptItem]``.

    TODO (пошаговый план реализации):
        1. Валидация входных данных:
           - Проверить, что `image_bytes` не пустой и `mime_type` относится к
             поддерживаемым форматам (`image/jpeg`, `image/png`, `image/webp`).
           - (Опционально) С помощью `PIL.Image` (`Pillow`) проверить корректность
             изображения и при необходимости уменьшить разрешение / сжать в JPEG,
             чтобы снизить размер payload и ускорить ответ Vision API.

        2. Кодирование изображения в base64:
           - Импортировать `base64` из стандартной библиотеки.
           - Закодировать байты: `b64_image = base64.b64encode(image_bytes).decode("utf-8")`.
           - Сформировать Data URL: `image_url = f"data:{mime_type};base64,{b64_image}"`.

        3. Подготовка системного промпта и тела запроса для Vision API:
           - Использовать настройки из `app.config.settings` (`llm_api_key`,
             `llm_base_url`, `llm_model`).
           - Рекомендуемый system prompt:
             "Ты — точный парсер кассовых и ресторанных чеков. Извлеки из изображения
             только товарные позиции / блюда и верни строго JSON-объект формата:
             {\"items\": [{\"name\": str, \"price\": float, \"quantity\": float}]}.
             Поле price должно содержать итоговую стоимость позиции в рублях (с учётом
             количества и скидок по строке). Игнорируй заголовки, адрес, ИНН, дату,
             строки 'ИТОГО', 'НДС', 'СДАЧА', 'ОПЛАТА' и служебную информацию.
             Никакого текста или markdown вокруг JSON."
           - Сформировать messages в OpenAI-совместимом формате:
             `role: "system"` + `role: "user"` с `content`:
             `[{"type": "text", "text": "Распознай позиции в этом чеке."},
               {"type": "image_url", "image_url": {"url": image_url}}]`.
           - Если провайдер поддерживает, передать `"response_format": {"type": "json_object"}`.

        4. Асинхронный HTTP-запрос через `httpx`:
           - Использовать `async with httpx.AsyncClient(timeout=60.0) as client:`.
           - Отправить `POST {settings.llm_base_url.rstrip('/')}/chat/completions`
             с заголовком `Authorization: Bearer {settings.llm_api_key}`.
           - Вызвать `response.raise_for_status()` и обработать сетевые/API ошибки.

        5. Парсинг и валидация JSON-ответа:
           - Извлечь текст ответа из `data["choices"][0]["message"]["content"]`.
           - На случай обёрток ```json ... ``` очистить markdown code fences перед `json.loads(...)`.
           - Проверить структуру словаря (`raw.get("items", [])`).
           - Для каждого элемента сгенерировать уникальный `id` (например, `str(uuid.uuid4())`)
             и провалидировать через `ReceiptItem(id=..., name=..., price=..., quantity=..., claimed_by=[])`.
           - Вернуть `list[ReceiptItem]`.
    """
    raise NotImplementedError("TODO: Implement parse_receipt_image")
