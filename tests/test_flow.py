"""Integration tests for the FairSplit backend API."""

import base64
from decimal import Decimal
import io
import json
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from app.config import settings
from app.main import app, storage


@pytest.fixture(autouse=True)
def _reset_storage_and_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Очищает in-memory хранилище и настраивает тестовые параметры LLM перед каждым тестом."""
    storage._rooms.clear()
    monkeypatch.setattr(settings, "llm_api_key", "test-api-key")
    monkeypatch.setattr(settings, "llm_base_url", "https://api.example.com/v1")
    monkeypatch.setattr(settings, "llm_model", "gpt-4o-mini")


@pytest.fixture()
def client() -> TestClient:
    """Возвращает TestClient для FastAPI приложения FairSplit."""
    return TestClient(app)


SAMPLE_PAYMENT_DETAILS = {
    "recipient_name": "Иван Иванович И.",
    "personal_acc": "40817810099910004312",
    "bank_name": "ПАО Сбербанк",
    "bic": "044525225",
    "corresp_acc": "30101810400000000225",
    "purpose": "Возврат долга по чеку (FairSplit)",
}


def _create_test_room(client: TestClient) -> dict:
    response = client.post(
        "/api/rooms",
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

    get_resp = client.get(f"/api/rooms/{created['room_id']}")
    assert get_resp.status_code == 200
    assert get_resp.json() == created

    not_found_resp = client.get("/api/rooms/NOPE99")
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
        "app.services.receipt_parser.httpx.AsyncClient.post",
        new=_mock_httpx_post(llm_raw_content),
    ):
        response = client.post(
            f"/api/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", b"fake-jpeg-bytes", "image/jpeg")},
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
    # 100.0 * 1 + 150.5 * 2 = 401.0
    assert data["total_amount"] == 401.0


def test_upload_receipt_handles_invalid_llm_json(client: TestClient) -> None:
    """Невалидный JSON от LLM корректно обрабатывается и возвращает 422, а не 500."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    with patch(
        "app.services.receipt_parser.httpx.AsyncClient.post",
        new=_mock_httpx_post("Извините, я не смог прочитать чек {broken json"),
    ):
        response = client.post(
            f"/api/rooms/{room_id}/receipt",
            files={"file": ("receipt.png", b"fake-png-bytes", "image/png")},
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
        "app.services.receipt_parser.httpx.AsyncClient.post",
        new=_mock_httpx_post(json.dumps(llm_items, ensure_ascii=False)),
    ):
        upload_resp = client.post(
            f"/api/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", b"fake-jpeg-bytes", "image/jpeg")},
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
            f"/api/rooms/{room_id}/claim",
            json={
                "item_id": item_id,
                "participant_id": pid,
                "participant_name": pname,
            },
        )
        assert claim_resp.status_code == 200

    room_resp = client.get(f"/api/rooms/{room_id}")
    assert room_resp.status_code == 200
    room_data = room_resp.json()

    assert room_data["items"][0]["claimed_by"] == ["p1", "p2", "p3"]
    owed_amounts = [Decimal(str(p["total_owed"])) for p in room_data["participants"]]
    assert owed_amounts == [Decimal("33.34"), Decimal("33.33"), Decimal("33.33")]
    assert sum(owed_amounts) == Decimal("100.00")


def test_generate_gost_qr_and_confirm_payment(client: TestClient) -> None:
    """Генерация ГОСТ QR-кода: валидный base64 PNG и корректная строка ST00012|..."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    llm_items = [
        {"name": "Стейк", "price": 1250.5, "quantity": 1},
    ]
    with patch(
        "app.services.receipt_parser.httpx.AsyncClient.post",
        new=_mock_httpx_post(json.dumps(llm_items, ensure_ascii=False)),
    ):
        upload_resp = client.post(
            f"/api/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", b"fake-jpeg-bytes", "image/jpeg")},
        )
    assert upload_resp.status_code == 200
    item_id = upload_resp.json()["items"][0]["id"]

    claim_resp = client.post(
        f"/api/rooms/{room_id}/claim",
        json={
            "item_id": item_id,
            "participant_id": "p1",
            "participant_name": "Дмитрий",
        },
    )
    assert claim_resp.status_code == 200

    qr_resp = client.get(f"/api/rooms/{room_id}/pay/p1")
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
    assert "Purpose=Возврат долга по чеку (FairSplit)" in gost_payload

    qr_b64 = qr_data["qr_code_base64"]
    assert not qr_b64.startswith("data:image/png;base64,")
    png_bytes = base64.b64decode(qr_b64, validate=True)
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(io.BytesIO(png_bytes)) as img:
        assert img.format == "PNG"
        assert img.width > 0 and img.height > 0

    confirm_resp = client.post(f"/api/rooms/{room_id}/pay/p1/confirm")
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["is_paid"] is True
