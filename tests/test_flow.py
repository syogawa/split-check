"""Integration tests for the SplitBill (FairSplit) backend API v1 and guest web."""

import base64
import io
import json
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from app.config import settings
from app.main import app, storage
from app.services.ocr import _compress_image
from fastapi.testclient import TestClient
from PIL import Image


@pytest.fixture(autouse=True)
def _reset_storage_and_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Настраивает тестовые параметры и очищает локальное хранилище перед каждым тестом."""
    monkeypatch.setattr(settings, "llm_api_key", "test-api-key")
    monkeypatch.setattr(settings, "llm_base_url", "https://api.example.com/v1")
    monkeypatch.setattr(settings, "llm_model", "google/gemini-2.5-flash")
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(settings, "public_base_url", "https://fairsplit.example")
    storage.clear()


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


def _create_test_room(client: TestClient, *, payment_url: str | None = None) -> dict:
    payload = {
        "owner_name": "Алексей",
        "payment_details": SAMPLE_PAYMENT_DETAILS,
    }
    if payment_url is not None:
        payload["payment_url"] = payment_url
    response = client.post("/api/v1/rooms", json=payload)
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


def test_create_room_returns_owner_and_share_url(client: TestClient) -> None:
    """Создание комнаты возвращает organizer ID, секретный токен и публичную ссылку."""
    created = _create_test_room(client)

    assert set(created) == {
        "room_id",
        "owner_participant_id",
        "owner_token",
        "share_url",
    }
    assert len(created["room_id"]) == 6
    assert created["owner_participant_id"].startswith("owner-")
    assert len(created["owner_token"]) >= 32
    assert created["share_url"] == f"https://fairsplit.example/r/{created['room_id']}"

    get_resp = client.get(f"/api/v1/rooms/{created['room_id']}")
    assert get_resp.status_code == 200
    room = get_resp.json()
    assert "owner_token" not in room
    assert created["owner_token"] not in get_resp.text
    assert room["owner_name"] == "Алексей"
    assert room["payment_details"] == SAMPLE_PAYMENT_DETAILS
    assert room["items"] == []
    assert room["total_amount"] == 0.0
    assert room["payment_url"] is None
    assert len(room["participants"]) == 1
    assert room["participants"][0]["id"] == created["owner_participant_id"]
    assert room["participants"][0]["name"] == "Алексей"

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
            headers={"X-Owner-Token": room["owner_token"]},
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
            headers={"X-Owner-Token": room["owner_token"]},
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )

    assert response.status_code == 200
    assert mock_post.await_count == 2
    assert response.json()["items"][0]["name"] == "Паста"


def test_upload_receipt_ocr_success_returns_only_real_items(client: TestClient) -> None:
    """Успешный OCR возвращает только позиции, распознанные моделью."""
    room = _create_test_room(client)
    room_id = room["room_id"]
    llm_items = [{"name": "Сырники", "price": 320.0, "quantity": 2}]
    llm_content = json.dumps(llm_items, ensure_ascii=False)

    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=_mock_httpx_post(llm_content),
    ):
        response = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            headers={"X-Owner-Token": room["owner_token"]},
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )

    assert response.status_code == 200
    data = response.json()
    assert [item["name"] for item in data["items"]] == ["Сырники"]
    assert data["total_amount"] == 640.0
    assert "резервный режим" not in response.text


def test_upload_receipt_ocr_timeout_returns_structured_error(
    client: TestClient,
) -> None:
    """Таймаут OCR: 503 + OCR_FAILED, мок-позиции не попадают в комнату."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=AsyncMock(side_effect=httpx.ReadTimeout("timeout")),
    ):
        response = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            headers={"X-Owner-Token": room["owner_token"]},
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["code"] == "OCR_FAILED"
    assert detail["retryable"] is True
    assert "не ответил вовремя" in detail["message"]
    assert "резервный режим" not in response.text

    room_data = client.get(f"/api/v1/rooms/{room_id}").json()
    assert room_data["items"] == []
    assert room_data["total_amount"] == 0.0


def test_manual_items_after_ocr_failure(client: TestClient) -> None:
    """После ошибки OCR организатор создаёт обычные позиции через PUT /items."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=AsyncMock(side_effect=httpx.ReadTimeout("timeout")),
    ):
        failed = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            headers={"X-Owner-Token": room["owner_token"]},
            files={"file": ("receipt.jpg", _make_test_image_bytes(), "image/jpeg")},
        )
    assert failed.status_code == 503
    assert client.get(f"/api/v1/rooms/{room_id}").json()["items"] == []

    put_items = client.put(
        f"/api/v1/rooms/{room_id}/items",
        headers={"X-Owner-Token": room["owner_token"]},
        json={
            "owner_participant_id": room["owner_participant_id"],
            "items": [
                {
                    "id": "manual-1",
                    "name": "Паста",
                    "price": 400.0,
                    "quantity": 1,
                    "claimed_by": [],
                },
                {
                    "id": "manual-2",
                    "name": "Чай",
                    "price": 50.0,
                    "quantity": 2,
                    "claimed_by": [],
                },
            ],
        },
    )
    assert put_items.status_code == 200
    saved = put_items.json()
    assert [item["name"] for item in saved["items"]] == ["Паста", "Чай"]
    assert saved["total_amount"] == 500.0

    guest_state = client.get(f"/api/v1/rooms/{room_id}").json()
    assert [item["name"] for item in guest_state["items"]] == ["Паста", "Чай"]
    assert "резервный режим" not in client.get(f"/r/{room_id}").text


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
            headers={"X-Owner-Token": room["owner_token"]},
            files={
                "file": (
                    "receipt.png",
                    _make_test_image_bytes(image_format="PNG"),
                    "image/png",
                )
            },
        )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "OCR_FAILED"
    assert detail["retryable"] is False
    assert detail["message"]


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
            headers={"X-Owner-Token": room["owner_token"]},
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
    owed_amounts = [
        Decimal(str(p["total_owed"]))
        for p in room_data["participants"]
        if p["id"] in {"p1", "p2", "p3"}
    ]
    assert owed_amounts == [Decimal("33.34"), Decimal("33.33"), Decimal("33.33")]
    assert sum(owed_amounts) == Decimal("100.00")


def test_generate_gost_qr_payment_data(client: TestClient) -> None:
    """Данные для оплаты: сумма долга, строка ST00012|... и валидный base64 PNG."""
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
            headers={"X-Owner-Token": room["owner_token"]},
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

    assert set(qr_data) == {
        "total_owed",
        "gost_payload",
        "qr_code_base64",
        "payment_url",
    }
    assert qr_data["total_owed"] == 1250.5
    assert qr_data["payment_url"] is None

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
            headers={"X-Owner-Token": room["owner_token"]},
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
            headers={"X-Owner-Token": room["owner_token"]},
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
    storage.mark_paid(room_id, "p1")

    room_after_confirm = client.get(f"/api/v1/rooms/{room_id}").json()
    marked = next(p for p in room_after_confirm["participants"] if p["id"] == "p1")
    assert marked["is_paid"] is True

    claim_second = client.post(
        f"/api/v1/rooms/{room_id}/claim",
        json={
            "item_id": fries_id,
            "participant_id": "p1",
            "participant_name": "Олег",
        },
    )
    assert claim_second.status_code == 200
    participant_state = next(
        p for p in claim_second.json()["participants"] if p["id"] == "p1"
    )
    assert participant_state["total_owed"] == 700.0
    assert participant_state["is_paid"] is False


def test_compress_image_resizes_large_image_to_1400px(client: TestClient) -> None:
    """Большая картинка (2500x2500) сжимается в ocr.py до <= 1400px в JPEG."""
    large_png_bytes = _make_test_image_bytes(
        width=2500, height=2500, image_format="PNG"
    )
    compressed_bytes = _compress_image(large_png_bytes)

    with Image.open(io.BytesIO(compressed_bytes)) as compressed_img:
        assert compressed_img.format == "JPEG"
        assert max(compressed_img.size) <= 1400
        assert compressed_img.size == (1400, 1400)

    room = _create_test_room(client)
    room_id = room["room_id"]
    mock_post = _mock_httpx_post(
        json.dumps(
            [{"name": "Салат", "price": 350.0, "quantity": 1}], ensure_ascii=False
        )
    )

    with patch("app.services.ocr.httpx.AsyncClient.post", new=mock_post):
        resp = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            headers={"X-Owner-Token": room["owner_token"]},
            files={"file": ("big_receipt.png", large_png_bytes, "image/png")},
        )

    assert resp.status_code == 200
    sent_payload = mock_post.call_args.kwargs["json"]
    sent_image_url = sent_payload["messages"][1]["content"][1]["image_url"]["url"]
    assert sent_image_url.startswith("data:image/jpeg;base64,")
    sent_b64 = sent_image_url.split(",", 1)[1]
    with Image.open(io.BytesIO(base64.b64decode(sent_b64))) as sent_img:
        assert max(sent_img.size) <= 1400


def test_guest_web_pages_and_immediate_guest_creation(client: TestClient) -> None:
    """Гость создаётся в комнате сразу, а гостевые страницы остаются доступны."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    assert client.get(f"/r/{room_id}").status_code == 200
    assert client.get("/r/NOPE99").status_code == 404
    assert client.get(f"/r/{room_id}/pay/p1").status_code == 200
    assert client.get(f"/r/{room_id}/success").status_code == 200
    assert client.get("/static/css/style.css").status_code == 200
    assert client.get("/static/js/room.js").status_code == 200

    guest_resp = client.post(
        "/api/v1/auth/guest",
        json={"room_id": room_id, "name": "Мария"},
    )
    assert guest_resp.status_code == 200
    guest = guest_resp.json()
    assert guest["participant_id"].startswith("guest-")
    assert guest["name"] == "Мария"

    room_data = client.get(f"/api/v1/rooms/{room_id}").json()
    assert any(
        participant["id"] == guest["participant_id"] and participant["name"] == "Мария"
        for participant in room_data["participants"]
    )

    unknown_room = client.post(
        "/api/v1/auth/guest",
        json={"room_id": "NOPE99", "name": "Мария"},
    )
    assert unknown_room.status_code == 404


def test_removed_payment_confirmation_endpoints_return_404(client: TestClient) -> None:
    """Webhook и ручное подтверждение оплаты выключены в MVP."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    webhook_resp = client.post(
        "/api/v1/webhooks/payment",
        json={
            "room_id": room_id,
            "participant_id": "p1",
            "status": "paid",
        },
    )
    assert webhook_resp.status_code == 404

    confirm_resp = client.post(f"/api/v1/rooms/{room_id}/pay/p1/confirm")
    assert confirm_resp.status_code == 404


def test_owner_edits_items_recalculates_totals_and_drops_bad_claims(
    client: TestClient,
) -> None:
    """PUT /items заменяет чек, пересчитывает доли и убирает claim'ы несуществующих гостей."""
    room = _create_test_room(client)
    room_id = room["room_id"]
    owner_id = room["owner_participant_id"]

    guest_resp = client.post(
        "/api/v1/auth/guest",
        json={"room_id": room_id, "name": "Мария"},
    )
    guest_id = guest_resp.json()["participant_id"]

    items = [
        {
            "id": "i1",
            "name": "Пицца",
            "price": 300.0,
            "quantity": 2,
            "claimed_by": [guest_id, "ghost-participant"],
        },
        {"id": "i2", "name": "Чай", "price": 50.0, "quantity": 1, "claimed_by": []},
    ]
    resp = client.put(
        f"/api/v1/rooms/{room_id}/items",
        headers={"X-Owner-Token": room["owner_token"]},
        json={"owner_participant_id": owner_id, "items": items},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_amount"] == 650.0
    assert data["items"][0]["claimed_by"] == [guest_id]

    participants = {p["id"]: p for p in data["participants"]}
    assert participants[guest_id]["total_owed"] == 600.0
    assert participants[owner_id]["total_owed"] == 0.0

    claim_resp = client.post(
        f"/api/v1/rooms/{room_id}/claim",
        json={"item_id": "i2", "participant_id": guest_id},
    )
    assert claim_resp.status_code == 200
    guest_after_claim = next(
        p for p in claim_resp.json()["participants"] if p["id"] == guest_id
    )
    assert guest_after_claim["total_owed"] == 650.0

    forbidden_no_header = client.put(
        f"/api/v1/rooms/{room_id}/items",
        json={"owner_participant_id": owner_id, "items": items},
    )
    assert forbidden_no_header.status_code == 403

    forbidden_wrong_token = client.put(
        f"/api/v1/rooms/{room_id}/items",
        headers={"X-Owner-Token": "wrong-token"},
        json={"owner_participant_id": owner_id, "items": items},
    )
    assert forbidden_wrong_token.status_code == 403

    missing_room = client.put(
        "/api/v1/rooms/NOPE99/items",
        headers={"X-Owner-Token": room["owner_token"]},
        json={"owner_participant_id": owner_id, "items": items},
    )
    assert missing_room.status_code == 404


def test_payment_url_is_returned_when_configured(client: TestClient) -> None:
    """Ссылка на перевод попадает в комнату и в данные для оплаты гостя."""
    payment_url = "https://pay.example.com/transfer/abc123"
    room = _create_test_room(client, payment_url=payment_url)
    room_id = room["room_id"]
    owner_id = room["owner_participant_id"]

    assert client.get(f"/api/v1/rooms/{room_id}").json()["payment_url"] == payment_url

    resp = client.put(
        f"/api/v1/rooms/{room_id}/items",
        headers={"X-Owner-Token": room["owner_token"]},
        json={
            "owner_participant_id": owner_id,
            "items": [
                {
                    "id": "i1",
                    "name": "Кофе",
                    "price": 100.0,
                    "quantity": 1,
                    "claimed_by": [owner_id],
                }
            ],
        },
    )
    assert resp.status_code == 200

    payment_resp = client.get(f"/api/v1/rooms/{room_id}/pay/{owner_id}")
    assert payment_resp.status_code == 200
    payment = payment_resp.json()
    assert payment["total_owed"] == 100.0
    assert payment["payment_url"] == payment_url
    assert payment["gost_payload"].startswith("ST00012|")
    assert payment["qr_code_base64"]


def _give_owner_debt(client: TestClient, room: dict, amount: float) -> None:
    """Начисляет долг организатору через PUT /items, чтобы страница оплаты была непустой."""
    owner_id = room["owner_participant_id"]
    resp = client.put(
        f"/api/v1/rooms/{room['room_id']}/items",
        headers={"X-Owner-Token": room["owner_token"]},
        json={
            "owner_participant_id": owner_id,
            "items": [
                {
                    "id": "i1",
                    "name": "Кофе",
                    "price": amount,
                    "quantity": 1,
                    "claimed_by": [owner_id],
                }
            ],
        },
    )
    assert resp.status_code == 200


def test_payment_page_shows_amount_qr_and_transfer_link(client: TestClient) -> None:
    """Страница оплаты показывает сумму, ГОСТ-QR и кнопку перевода по валидной ссылке."""
    payment_url = "https://pay.example.com/transfer/abc123"
    room = _create_test_room(client, payment_url=payment_url)
    _give_owner_debt(client, room, 150.0)

    page = client.get(f"/r/{room['room_id']}/pay/{room['owner_participant_id']}")
    assert page.status_code == 200
    html = page.text
    assert "150.00 ₽" in html
    assert "data:image/png;base64," in html
    assert 'alt="Платёжный QR-код по ГОСТ Р 56042-2014"' in html
    assert "Открыть ссылку на перевод" in html
    assert f'href="{payment_url}"' in html
    assert "Перевод по реквизитам. Оплата не подтверждается автоматически" in html
    assert "Я оплатил" not in html
    assert "Оплачено" not in html
    assert "/confirm" not in html


def test_payment_page_hides_transfer_link_without_payment_url(
    client: TestClient,
) -> None:
    """Без payment_url страница показывает только QR и реквизиты."""
    room = _create_test_room(client)
    _give_owner_debt(client, room, 100.0)

    page = client.get(f"/r/{room['room_id']}/pay/{room['owner_participant_id']}")
    assert page.status_code == 200
    assert "data:image/png;base64," in page.text
    assert "Открыть ссылку на перевод" not in page.text
    assert "Перевод по реквизитам. Оплата не подтверждается автоматически" in page.text


def test_payment_page_without_debt_shows_message_instead_of_qr(
    client: TestClient,
) -> None:
    """При total_owed <= 0 показывается сообщение, а не пустой QR."""
    room = _create_test_room(client, payment_url="https://pay.example.com/transfer")
    room_id = room["room_id"]

    page = client.get(f"/r/{room_id}/pay/{room['owner_participant_id']}")
    assert page.status_code == 200
    assert "Сумма долга равна 0 ₽" in page.text
    assert "data:image/png;base64," not in page.text
    assert "Открыть ссылку на перевод" not in page.text

    unknown = client.get(f"/r/{room_id}/pay/p1")
    assert unknown.status_code == 200
    assert "Сумма долга равна 0 ₽" in unknown.text
    assert "data:image/png;base64," not in unknown.text


@pytest.mark.parametrize(
    "bad_url",
    [
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "ftp://pay.example.com/transfer",
        "pay.example.com/transfer",
        "http://",
        "//pay.example.com/transfer",
    ],
)
def test_create_room_rejects_unsafe_payment_url(
    client: TestClient, bad_url: str
) -> None:
    """payment_url принимает только http/https и не принимает произвольные схемы."""
    response = client.post(
        "/api/v1/rooms",
        json={
            "owner_name": "Алексей",
            "payment_details": SAMPLE_PAYMENT_DETAILS,
            "payment_url": bad_url,
        },
    )
    assert response.status_code == 422
    assert "payment_url" in response.json()["detail"][0]["loc"]


def test_confirm_and_webhook_are_not_exposed(client: TestClient) -> None:
    """Подтверждение оплаты и webhook недоступны и в API, и в гостевом JS."""
    room = _create_test_room(client)
    room_id = room["room_id"]

    confirm_resp = client.post(f"/api/v1/rooms/{room_id}/pay/p1/confirm")
    assert confirm_resp.status_code == 404

    webhook_resp = client.post(
        "/api/v1/webhooks/payment",
        json={"room_id": room_id, "participant_id": "p1", "status": "paid"},
    )
    assert webhook_resp.status_code == 404

    js = client.get("/static/js/room.js").text
    assert "/confirm" not in js
    assert "Я оплатил" not in js


def test_guest_flow_login_claim_reload_and_persist_selection(
    client: TestClient,
) -> None:
    """Гость входит через /auth/guest, выбирает позицию и видит её после перезагрузки."""
    room = _create_test_room(client, payment_url="https://pay.example.com/transfer")
    room_id = room["room_id"]
    owner_id = room["owner_participant_id"]

    put_items = client.put(
        f"/api/v1/rooms/{room_id}/items",
        headers={"X-Owner-Token": room["owner_token"]},
        json={
            "owner_participant_id": owner_id,
            "items": [
                {
                    "id": "g1",
                    "name": "Пицца",
                    "price": 500.0,
                    "quantity": 1,
                    "claimed_by": [],
                },
                {
                    "id": "g2",
                    "name": "Лимонад",
                    "price": 100.0,
                    "quantity": 2,
                    "claimed_by": [],
                },
            ],
        },
    )
    assert put_items.status_code == 200

    room_page = client.get(f"/r/{room_id}")
    assert room_page.status_code == 200
    assert "Скопировать ссылку" in room_page.text

    js = client.get("/static/js/room.js").text
    assert "room_id: roomId" in js
    assert "localStorage.setItem(STORAGE_KEY" in js

    # Старый JS отправлял только name — backend обязан получить room_id.
    missing_room = client.post("/api/v1/auth/guest", json={"name": "Анна"})
    assert missing_room.status_code == 422

    login = client.post(
        "/api/v1/auth/guest",
        json={"room_id": room_id, "name": "Анна"},
    )
    assert login.status_code == 200
    guest = login.json()
    assert guest["name"] == "Анна"
    guest_id = guest["participant_id"]
    assert guest_id.startswith("guest-")

    claim = client.post(
        f"/api/v1/rooms/{room_id}/claim",
        json={
            "item_id": "g1",
            "participant_id": guest_id,
            "participant_name": guest["name"],
        },
    )
    assert claim.status_code == 200
    claimed_state = claim.json()
    assert claimed_state["items"][0]["claimed_by"] == [guest_id]
    anna = next(p for p in claimed_state["participants"] if p["id"] == guest_id)
    assert anna["total_owed"] == 500.0

    # Перезагрузка страницы: JS заново читает комнату, выбор остаётся на сервере.
    reloaded = client.get(f"/api/v1/rooms/{room_id}")
    assert reloaded.status_code == 200
    restored_state = reloaded.json()
    assert restored_state["items"][0]["claimed_by"] == [guest_id]
    restored_anna = next(
        p for p in restored_state["participants"] if p["id"] == guest_id
    )
    assert restored_anna["total_owed"] == 500.0

    # Второй гость видит позицию уже разобранной и присоединяется к ней.
    second_login = client.post(
        "/api/v1/auth/guest",
        json={"room_id": room_id, "name": "Борис"},
    )
    assert second_login.status_code == 200
    second_id = second_login.json()["participant_id"]
    shared = client.post(
        f"/api/v1/rooms/{room_id}/claim",
        json={"item_id": "g1", "participant_id": second_id},
    )
    assert shared.status_code == 200
    shared_state = shared.json()
    assert shared_state["items"][0]["claimed_by"] == [guest_id, second_id]
    for participant_id in (guest_id, second_id):
        owed = next(
            p["total_owed"]
            for p in shared_state["participants"]
            if p["id"] == participant_id
        )
        assert owed == 250.0

    payment_page = client.get(f"/r/{room_id}/pay/{guest_id}")
    assert payment_page.status_code == 200
    assert "250.00 ₽" in payment_page.text
    assert "data:image/png;base64," in payment_page.text
    assert "Открыть ссылку на перевод" in payment_page.text
    assert "Скопировать ссылку" in payment_page.text
    assert "Я оплатил" not in payment_page.text


def test_upload_receipt_requires_valid_owner_token(client: TestClient) -> None:
    """POST /receipt без X-Owner-Token или с неверным токеном возвращает 403."""
    room = _create_test_room(client)
    room_id = room["room_id"]
    image_bytes = _make_test_image_bytes()

    with patch("app.services.ocr.httpx.AsyncClient.post", new=AsyncMock()) as mock_post:
        no_header = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            files={"file": ("receipt.jpg", image_bytes, "image/jpeg")},
        )
        wrong_token = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            headers={"X-Owner-Token": "invalid-token"},
            files={"file": ("receipt.jpg", image_bytes, "image/jpeg")},
        )

    assert no_header.status_code == 403
    assert wrong_token.status_code == 403
    assert mock_post.await_count == 0


def test_guest_pages_escape_xss_and_reject_invalid_room_id(client: TestClient) -> None:
    """HTML-страницы не допускают Reflected XSS через room_id и валидируют формат кода."""
    for path in (
        "/r/<img src=x onerror=alert(1)>/success",
        "/r/<script>",
    ):
        resp = client.get(path)
        assert resp.status_code == 404
        assert "<script>" not in resp.text
        assert "<SCRIPT>" not in resp.text
        assert "<img " not in resp.text
        assert "<IMG " not in resp.text
        assert "&lt;" in resp.text


def test_upload_receipt_rejects_files_over_10mb(
    client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Загрузка файла больше 10 МБ возвращает 413 Payload Too Large без вызова OCR."""
    monkeypatch.setattr(settings, "receipts_dir", str(tmp_path))
    room = _create_test_room(client)
    room_id = room["room_id"]
    oversized = b"\xff\xd8\xff" + b"0" * (10 * 1024 * 1024 + 1)

    with patch("app.services.ocr.httpx.AsyncClient.post", new=AsyncMock()) as mock_post:
        resp = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            headers={"X-Owner-Token": room["owner_token"]},
            files={"file": ("../../evil.exe", oversized, "image/jpeg")},
        )

    assert resp.status_code == 413
    assert mock_post.await_count == 0
    assert list(tmp_path.iterdir()) == []


def test_upload_receipt_ignores_client_filename_and_uses_uuid(
    client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """upload_receipt игнорирует file.filename и сохраняет файл под UUID-именем."""
    monkeypatch.setattr(settings, "receipts_dir", str(tmp_path))
    room = _create_test_room(client)
    room_id = room["room_id"]
    llm_items = [{"name": "Кофе", "price": 150.0, "quantity": 1}]

    with patch(
        "app.services.ocr.httpx.AsyncClient.post",
        new=_mock_httpx_post(json.dumps(llm_items, ensure_ascii=False)),
    ):
        resp = client.post(
            f"/api/v1/rooms/{room_id}/receipt",
            headers={"X-Owner-Token": room["owner_token"]},
            files={
                "file": (
                    "..\\..\\evil.exe",
                    _make_test_image_bytes(image_format="PNG"),
                    "image/png",
                )
            },
        )

    assert resp.status_code == 200
    saved_files = list(tmp_path.iterdir())
    assert len(saved_files) == 1
    assert saved_files[0].name.startswith(f"receipts_{room_id}_")
    assert saved_files[0].name.endswith(".png")
    assert "evil" not in saved_files[0].name


def test_put_items_preserves_concurrent_guest_claims(client: TestClient) -> None:
    """PUT /items не затирает выбор гостей, сделанный параллельно в БД."""
    room = _create_test_room(client)
    room_id = room["room_id"]
    headers = {"X-Owner-Token": room["owner_token"]}

    initial = client.put(
        f"/api/v1/rooms/{room_id}/items",
        headers=headers,
        json={
            "items": [
                {
                    "id": "i1",
                    "name": "Пицца",
                    "price": 500.0,
                    "quantity": 1,
                    "claimed_by": [],
                }
            ]
        },
    )
    assert initial.status_code == 200

    guest_id = client.post(
        "/api/v1/auth/guest",
        json={"room_id": room_id, "name": "Анна"},
    ).json()["participant_id"]

    claimed = client.post(
        f"/api/v1/rooms/{room_id}/claim",
        json={"item_id": "i1", "participant_id": guest_id},
    )
    assert claimed.status_code == 200

    # Организатор отправляет правку цены со старым пустым claimed_by.
    updated = client.put(
        f"/api/v1/rooms/{room_id}/items",
        headers=headers,
        json={
            "items": [
                {
                    "id": "i1",
                    "name": "Пицца Пепперони",
                    "price": 550.0,
                    "quantity": 1,
                    "claimed_by": [],
                }
            ]
        },
    )
    assert updated.status_code == 200
    data = updated.json()
    assert data["items"][0]["claimed_by"] == [guest_id]
    anna = next(p for p in data["participants"] if p["id"] == guest_id)
    assert anna["total_owed"] == 550.0


def test_gost_qr_uses_decimal_kopecks_precision() -> None:
    """build_gost_payment_string считает копейки через Decimal ROUND_HALF_UP."""
    from app.schemas import PaymentDetails
    from app.services.qr_generator import build_gost_payment_string

    payload = build_gost_payment_string(
        payment_details=PaymentDetails(**SAMPLE_PAYMENT_DETAILS),
        amount_rub=19.995,
    )
    assert "|Sum=2000|" in payload


def test_generate_payment_qr_supports_gost_and_payment_url() -> None:
    """generate_payment_qr кодирует ГОСТ-строку или безопасный payment_url."""
    import base64

    from app.schemas import PaymentDetails
    from app.services.qr_generator import generate_payment_qr

    gost_payload, gost_qr = generate_payment_qr(
        payment_details=PaymentDetails(**SAMPLE_PAYMENT_DETAILS),
        amount_rub=123.45,
    )
    assert gost_payload.startswith("ST00012|")
    assert "|Sum=12345|" in gost_payload
    assert base64.b64decode(gost_qr).startswith(b"\x89PNG")

    link_payload, link_qr = generate_payment_qr(
        payment_details=None,
        amount_rub=123.45,
        payment_url="https://www.tinkoff.ru/rm/test123",
    )
    assert link_payload == ""
    assert base64.b64decode(link_qr).startswith(b"\x89PNG")
    assert link_qr != gost_qr

    with pytest.raises(ValueError):
        generate_payment_qr(
            payment_details=None,
            amount_rub=123.45,
            payment_url="javascript:alert(1)",
        )

    with pytest.raises(ValueError):
        generate_payment_qr(payment_details=None, amount_rub=123.45, payment_url=None)


def test_create_room_without_payment_details_and_update_payment_url_flow(
    client: TestClient,
) -> None:
    """Комната создаётся только с именем, а ссылка оплаты настраивается на этапе оплаты."""
    create_resp = client.post("/api/v1/rooms", json={"owner_name": "Алексей"})
    assert create_resp.status_code == 201
    room = create_resp.json()
    room_id = room["room_id"]
    owner_id = room["owner_participant_id"]

    unauth_resp = client.put(
        f"/api/v1/rooms/{room_id}/payment",
        json={"payment_url": "https://pay.example.com/bank/123"},
    )
    assert unauth_resp.status_code == 403

    update_resp = client.put(
        f"/api/v1/rooms/{room_id}/payment",
        headers={"X-Owner-Token": room["owner_token"]},
        json={"payment_url": "https://pay.example.com/bank/123"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["payment_url"] == "https://pay.example.com/bank/123"
    assert update_resp.json()["payment_details"] is None

    _give_owner_debt(client, room, 250.5)

    pay_resp = client.get(f"/api/v1/rooms/{room_id}/pay/{owner_id}")
    assert pay_resp.status_code == 200
    pay_data = pay_resp.json()
    assert pay_data["total_owed"] == 250.5
    assert pay_data["gost_payload"] == ""
    assert pay_data["payment_url"] == "https://pay.example.com/bank/123"
    assert pay_data["qr_code_base64"]

    page = client.get(f"/r/{room_id}/pay/{owner_id}")
    assert page.status_code == 200
    html = page.text
    assert "250.50 ₽" in html
    assert "data:image/png;base64," in html
    assert "Перейти к оплате в банк" in html
    assert 'href="https://pay.example.com/bank/123"' in html
