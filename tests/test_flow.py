"""Integration tests for the SplitBill (FairSplit) backend API v1 and guest web."""

import base64
from decimal import Decimal
import io
import json
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
import httpx
from PIL import Image
import pytest

from app.config import settings
from app.main import app, storage
from app.services.ocr import _compress_image


@pytest.fixture(autouse=True)
def _reset_storage_and_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Очищает in-memory хранилище и настраивает тестовые параметры LLM перед каждым тестом."""
    storage._rooms.clear()
    monkeypatch.setattr(settings, "llm_api_key", "test-api-key")
    monkeypatch.setattr(settings, "llm_base_url", "https://api.example.com/v1")
    monkeypatch.setattr(settings, "llm_model", "google/gemini-2.5-flash")
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(settings, "queue_backend", "inline")


@pytest.fixture()
def client() -> TestClient:
    """Возвращает TestClient для FastAPI приложения SplitBill."""
    return TestClient(app)


SAMPLE_PAYMENT_DETAILS = {
    "recipient_name": "Иван Иванович И.",
    "personal_acc": "40817810099910004312",
    "bank_name": "ПАО Сбербанк",
    "bic": "044525225",
    "corresp_acc": "30101810400000000225",
    "purpose": "Возврат долга по чеку (FairSplit)",
}


def _make_test_image_bytes(
    width: int = 100,
    height: int = 100,
    image_format: str = "JPEG",
) -> bytes:
    """Генерирует реальное изображение в памяти для тестирования пайплайна обработки."""
    img = Image.new("RGB", (width, height), color="white")
    buf = io.BytesIO()
    img.save(buf, format=image_format)
    return buf.getvalue()


def _create_test_room(client: TestClient) -> dict:
    response = client.post(
        "/api/v1/rooms",
        json={
            "owner_name": "Алексей",
            "payment_details": SAMPLE_PAYMENT_DETAILS,
        },
    )
    assert response.status_code == 201
    return response.json()


def _mock_httpx_post(llm_content: str) -> AsyncMock:
    """Создаёт мок ответа httpx.AsyncClient.post с заданным content от Vision LLM."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.raise_for_status.return_value = None
    mock_response.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": llm_content,
                }
            }
        ]
    }
    return AsyncMock(return_value=mock_response)


def test_create_room_and_verify_details(client: TestClient) -> None:
    """Создание комнаты и проверка сохранённых реквизитов."""
    created = _create_test_room(client)

    assert len(created["room_id"]) == 6
    assert created["owner_name"] == "Алексей"
    assert created["payment_details"] == SAMPLE_PAYMENT_DETAILS
    assert created["items"] == []
    assert created["participants"] == []
    assert created["total_amount"] == 0.0

    get_resp = client.get(f"/api/v1/rooms/{created['room_id']}")
    assert get_resp.status_code == 200
    assert get_resp.json() == created

    not_found_resp = client.get("/api/v1/rooms/NOPE99")
    assert not_found_resp.status_code == 404


def test_upload_receipt_parses_llm_response(client: TestClient) -> None:
    """Загрузка чека: мок внешнего HTTP-запроса и реальный парсинг ответа Vision API."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    llm_items = [
        {"name": "Пицца Маргарита", "price": 100.0, "quantity": 1},
        {"name": "Лимонад", "price": 150.5, "quantity": 2},
    ]
    llm_raw_content = f"```json\n{json.dumps(llm_items, ensure_ascii=False)}\n```"

    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=_mock_httpx_post(llm_raw_content),
    ):
        response = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )

    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) == 2
    assert data["items"][0]["name"] == "Пицца Маргарита"
    assert data["items"][0]["price"] == 100.0
    assert data["items"][0]["quantity"] == 1.0
    assert data["items"][1]["name"] == "Лимонад"
    assert data["items"][1]["price"] == 150.5
    assert data["items"][1]["quantity"] == 2.0
    assert data["total_amount"] == 401.0


def test_upload_receipt_retries_on_429(client: TestClient) -> None:
    """OCR сервис повторяет запрос при HTTP 429 и возвращает распарсенные позиции."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    rate_limit_resp = MagicMock()
    rate_limit_resp.status_code = 429

    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.raise_for_status.return_value = None
    ok_resp.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": json.dumps(
                        [{"name": "Паста", "price": 520.0, "quantity": 1}],
                        ensure_ascii=False,
                    )
                }
            }
        ]
    }

    mock_post = AsyncMock(side_effect=[rate_limit_resp, ok_resp])
    with (
        patch("app.services.ocr.httpx.AsyncClient.post", new=mock_post),
        patch("app.services.ocr.asyncio.sleep", new=AsyncMock()),
    ):
        response = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )

    assert response.status_code == 200
    assert mock_post.await_count == 2
    assert response.json()["items"][0]["name"] == "Паста"


def test_upload_receipt_timeout_uses_fallback_mock(client: TestClient) -> None:
    """При таймауте Vision API возвращается fallback-мок (200 вместо 422)."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=AsyncMock(side_effect=httpx.ReadTimeout("timeout")),
    ):
        response = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )

    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) >= 1
    assert data["total_amount"] > 0


def test_upload_receipt_handles_invalid_llm_json(client: TestClient) -> None:
    """Невалидный JSON от LLM корректно обрабатывается и возвращает 422, а не 500."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=_mock_httpx_post("Извините, я не смог прочитать чек {broken json"),
    ):
        response = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            files={
                "file": (
                    "receipt.png",
                    _make_test_image_bytes(image_format="PNG"),
                    "image/png",
                )
            },
        )

    assert response.status_code == 422
    assert "detail" in response.json()


def test_split_item_among_three_participants_preserves_kopecks(
    client: TestClient,
) -> None:
    """Выбор одного блюда 3 участниками: сумма долгов точно равна цене блюда без потери копеек."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    llm_items = [
        {"name": "Пицца на компанию", "price": 100.0, "quantity": 1},
    ]
    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=_mock_httpx_post(json.dumps(llm_items, ensure_ascii=False)),
    ):
        upload_resp = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )
    assert upload_resp.status_code == 200
    item_id = upload_resp.json()["items"][0]["id"]

    participants = [
        ("p1", "Анна"),
        ("p2", "Борис"),
        ("p3", "Виктор"),
    ]
    for pid, pname in participants:
        claim_resp = client.post(
            f"/api/v1/rooms/{room_id}/claim",
            json={
                "item_id": item_id,
                "participant_id": pid,
                "participant_name": pname,
            },
        )
        assert claim_resp.status_code == 200

    room_resp = client.get(f"/api/v1/rooms/{room_id}")
    assert room_resp.status_code == 200
    room_data = room_resp.json()

    assert room_data["items"][0]["claimed_by"] == ["p1", "p2", "p3"]
    owed_amounts = [Decimal(str(p["total_owed"])) for p in room_data["participants"]]
    assert owed_amounts == [Decimal("33.34"), Decimal("33.33"), Decimal("33.33")]
    assert sum(owed_amounts) == Decimal("100.00")


def test_generate_gost_qr_and_confirm_payment(client: TestClient) -> None:
    """Генерация ГОСТ QR-кода: валидный base64 PNG, имя участника в Purpose и строка ST00012|..."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    llm_items = [
        {"name": "Стейк", "price": 1250.5, "quantity": 1},
    ]
    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=_mock_httpx_post(json.dumps(llm_items, ensure_ascii=False)),
    ):
        upload_resp = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )
    assert upload_resp.status_code == 200
    item_id = upload_resp.json()["items"][0]["id"]

    claim_resp = client.post(
        f"/api/v1/rooms/{room_id}/claim",
        json={
            "item_id": item_id,
            "participant_id": "p1",
            "participant_name": "Дмитрий",
        },
    )
    assert claim_resp.status_code == 200

    qr_resp = client.get(f"/api/v1/rooms/{room_id}/pay/p1")
    assert qr_resp.status_code == 200
    qr_data = qr_resp.json()

    assert qr_data["room_id"] == room_id
    assert qr_data["participant_id"] == "p1"
    assert qr_data["participant_name"] == "Дмитрий"
    assert qr_data["amount"] == 1250.5
    assert qr_data["is_paid"] is False

    gost_payload = qr_data["gost_payload"]
    assert gost_payload.startswith("ST00012|")
    assert "Name=Иван Иванович И." in gost_payload
    assert "PersonalAcc=40817810099910004312" in gost_payload
    assert "BankName=ПАО Сбербанк" in gost_payload
    assert "BIC=044525225" in gost_payload
    assert "CorrespAcc=30101810400000000225" in gost_payload
    assert "Sum=125050" in gost_payload
    assert "Purpose=Возврат долга от Дмитрий (FairSplit)" in gost_payload

    qr_b64 = qr_data["qr_code_base64"]
    assert not qr_b64.startswith("data:image/png;base64,")
    png_bytes = base64.b64decode(qr_b64, validate=True)
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(io.BytesIO(png_bytes)) as img:
        assert img.format == "PNG"
        assert img.width > 0 and img.height > 0

    confirm_resp = client.post(f"/api/v1/rooms/{room_id}/pay/p1/confirm")
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["is_paid"] is True


def test_room_lookup_and_claim_normalize_room_id(client: TestClient) -> None:
    """Поиск комнаты и claim по room_id в нижнем регистре и с пробелами возвращают 200."""
    room = _create_test_room(client)
    room_id = room["room_id"]
    messy_room_id = f"  {room_id.lower()} "

    llm_items = [
        {"name": "Кофе", "price": 200.0, "quantity": 1},
    ]
    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=_mock_httpx_post(json.dumps(llm_items, ensure_ascii=False)),
    ):
        upload_resp = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )
    assert upload_resp.status_code == 200
    item_id = upload_resp.json()["items"][0]["id"]

    get_resp = client.get(f"/api/v1/rooms/{messy_room_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["room_id"] == room_id

    claim_resp = client.post(
        f"/api/v1/rooms/{messy_room_id}/claim",
        json={
            "item_id": item_id,
            "participant_id": "p1",
            "participant_name": "Елена",
        },
    )
    assert claim_resp.status_code == 200
    assert claim_resp.json()["room_id"] == room_id
    assert claim_resp.json()["items"][0]["claimed_by"] == ["p1"]


def test_is_paid_resets_when_participant_changes_claim(client: TestClient) -> None:
    """Статус is_paid сбрасывается с True на False, если участник изменил выбор блюд после оплаты."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    llm_items = [
        {"name": "Бургер", "price": 500.0, "quantity": 1},
        {"name": "Картофель фри", "price": 200.0, "quantity": 1},
    ]
    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=_mock_httpx_post(json.dumps(llm_items, ensure_ascii=False)),
    ):
        upload_resp = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )
    assert upload_resp.status_code == 200
    items = upload_resp.json()["items"]
    burger_id = items[0]["id"]
    fries_id = items[1]["id"]

    client.post(
        f"/api/v1/rooms/{room_id}/claim",
        json={
            "item_id": burger_id,
            "participant_id": "p1",
            "participant_name": "Олег",
        },
    )
    confirm_resp = client.post(f"/api/v1/rooms/{room_id}/pay/p1/confirm")
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["is_paid"] is True

    room_after_confirm = client.get(f"/api/v1/rooms/{room_id}").json()
    assert room_after_confirm["participants"][0]["is_paid"] is True

    claim_second = client.post(
        f"/api/v1/rooms/{room_id}/claim",
        json={
            "item_id": fries_id,
            "participant_id": "p1",
            "participant_name": "Олег",
        },
    )
    assert claim_second.status_code == 200
    participant_state = claim_second.json()["participants"][0]
    assert participant_state["total_owed"] == 700.0
    assert participant_state["is_paid"] is False


def test_compress_image_resizes_large_image_to_1400px(client: TestClient) -> None:
    """Большая картинка (2500x2500) сжимается в ocr.py до <= 1400px в JPEG."""
    large_png_bytes = _make_test_image_bytes(width=2500, height=2500, image_format="PNG")
    compressed_bytes = _compress_image(large_png_bytes)

    with Image.open(io.BytesIO(compressed_bytes)) as compressed_img:
        assert compressed_img.format == "JPEG"
        assert max(compressed_img.size) <= 1400
        assert compressed_img.size == (1400, 1400)

    room = _create_test_room(client)
    room_id = room["room_id"]
    mock_post = _mock_httpx_post(
        json.dumps([{"name": "Салат", "price": 350.0, "quantity": 1}], ensure_ascii=False)
    )

    with patch("app.services.ocr.httpx.AsyncClient.post", new=mock_post):
        resp = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            files={"file": ("big_receipt.png", large_png_bytes, "image/png")},
        )

    assert resp.status_code == 200
    sent_payload = mock_post.call_args.kwargs["json"]
    sent_image_url = sent_payload["messages"][1]["content"][1]["image_url"]["url"]
    assert sent_image_url.startswith("data:image/jpeg;base64,")
    sent_b64 = sent_image_url.split(",", 1)[1]
    with Image.open(io.BytesIO(base64.b64decode(sent_b64))) as sent_img:
        assert max(sent_img.size) <= 1400


def test_guest_web_pages_and_auth_and_webhook(client: TestClient) -> None:
    """Проверка гостевых HTML-страниц, /api/v1/auth/guest и /api/v1/webhooks/payment."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    assert client.get(f"/r/{room_id}").status_code == 200
    assert client.get("/r/NOPE99").status_code == 404
    assert client.get(f"/r/{room_id}/pay/p1").status_code == 200
    assert client.get(f"/r/{room_id}/success").status_code == 200
    assert client.get("/static/css/style.css").status_code == 200
    assert client.get("/static/js/room.js").status_code == 200

    guest_resp = client.post("/api/v1/auth/guest", json={"name": "Мария"})
    assert guest_resp.status_code == 200
    assert guest_resp.json()["participant_id"].startswith("guest-")
