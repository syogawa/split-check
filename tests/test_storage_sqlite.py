"""Tests for persistent SQLite room storage."""

import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from app.config import settings
from app.schemas import PaymentDetails, ReceiptItem
from app.storage import (
    ItemNotFoundError,
    ParticipantNotFoundError,
    RoomNotFoundError,
    RoomStorageRouter,
    SQLiteRoomStorage,
)
from scripts.seed_demo import seed_demo_room

PAYMENT_DETAILS = PaymentDetails(
    recipient_name="Иван Иванович И.",
    personal_acc="40817810099910004312",
    bank_name="ПАО Сбербанк",
    bic="044525225",
    corresp_acc="30101810400000000225",
    purpose="Возврат долга по чеку (FairSplit)",
)


def _item(item_id: str, name: str, price: float, quantity: float = 1.0) -> ReceiptItem:
    return ReceiptItem(
        id=item_id,
        name=name,
        price=price,
        quantity=quantity,
        claimed_by=[],
    )


def test_sqlite_room_survives_storage_reopen(tmp_path) -> None:
    """Комната, позиции, claim'ы и оплата восстанавливаются после переоткрытия БД."""
    db_path = tmp_path / "rooms.db"

    first_storage = SQLiteRoomStorage(db_path)
    assert db_path.exists()

    room = first_storage.create_room("Алексей", PAYMENT_DETAILS)
    first_storage.save_items(
        room.room_id,
        [
            _item("i1", "Пицца", 100.0, 2.0),
            _item("i2", "Чай", 50.0),
        ],
    )
    first_storage.toggle_claim(room.room_id, "i1", "p1", "Анна")
    first_storage.toggle_claim(room.room_id, "i1", "p2", "Борис")
    first_storage.toggle_claim(room.room_id, "i2", "p1", "Анна")
    first_storage.mark_paid(room.room_id, "p1")

    reopened_storage = SQLiteRoomStorage(db_path)
    restored = reopened_storage.get_room(f"  {room.room_id.lower()} ")

    assert restored is not None
    assert restored.room_id == room.room_id
    assert restored.owner_name == "Алексей"
    assert restored.payment_details == PAYMENT_DETAILS
    assert restored.total_amount == 250.0

    items = {item.id: item for item in restored.items}
    assert items["i1"].claimed_by == ["p1", "p2"]
    assert items["i2"].claimed_by == ["p1"]

    participants = {
        participant.id: participant for participant in restored.participants
    }
    assert participants["p1"].name == "Анна"
    assert participants["p1"].total_owed == 150.0
    assert participants["p1"].is_paid is True
    assert participants["p2"].total_owed == 100.0
    assert participants["p2"].is_paid is False


def test_sqlite_claim_unclaim_and_payment_keep_existing_behavior(tmp_path) -> None:
    """Claim/unclaim, переименование и mark_paid работают как в in-memory версии."""
    storage = SQLiteRoomStorage(tmp_path / "rooms.db")
    room = storage.create_room("Алексей", PAYMENT_DETAILS)
    storage.save_items(room.room_id, [_item("i1", "Стейк", 99.99)])

    claimed = storage.toggle_claim(room.room_id, "i1", "p1", "Анна")
    anna = next(p for p in claimed.participants if p.id == "p1")
    assert anna.total_owed == 99.99
    assert anna.is_paid is False

    storage.mark_paid(room.room_id, "p1")
    paid = storage.get_room(room.room_id)
    assert paid is not None
    assert next(p for p in paid.participants if p.id == "p1").is_paid is True

    unclaimed = storage.toggle_claim(room.room_id, "i1", "p1", "Анна")
    anna = next(p for p in unclaimed.participants if p.id == "p1")
    assert anna.total_owed == 0.0
    assert anna.is_paid is False

    renamed = storage.toggle_claim(room.room_id, "i1", "p1", "Анна Петровна")
    anna = next(p for p in renamed.participants if p.id == "p1")
    assert anna.name == "Анна Петровна"
    assert anna.total_owed == 99.99

    with pytest.raises(ItemNotFoundError):
        storage.toggle_claim(room.room_id, "missing-item", "p1")
    with pytest.raises(ParticipantNotFoundError):
        storage.mark_paid(room.room_id, "missing-participant")
    with pytest.raises(RoomNotFoundError):
        storage.toggle_claim("NOPE99", "i1", "p1")
    assert storage.get_room("NOPE99") is None


def test_sqlite_concurrent_claims_and_payments_do_not_lose_updates(tmp_path) -> None:
    """Параллельные claim'ы и mark_paid не теряют обновления благодаря транзакциям."""
    storage = SQLiteRoomStorage(tmp_path / "rooms.db")
    room = storage.create_room("Алексей", PAYMENT_DETAILS)
    storage.save_items(room.room_id, [_item("shared", "Общее блюдо", 120.0)])

    participants = [f"p{index}" for index in range(8)]
    barrier = threading.Barrier(len(participants))

    def claim(participant_id: str) -> None:
        barrier.wait(timeout=10)
        storage.toggle_claim(
            room.room_id,
            "shared",
            participant_id,
            f"Участник {participant_id}",
        )

    with ThreadPoolExecutor(max_workers=len(participants)) as executor:
        list(executor.map(claim, participants))

    restored = storage.get_room(room.room_id)
    assert restored is not None
    assert len(restored.items[0].claimed_by) == len(participants)
    assert sorted(restored.items[0].claimed_by) == sorted(participants)
    assert sum(
        Decimal(str(participant.total_owed)) for participant in restored.participants
    ) == Decimal("120.00")

    payment_barrier = threading.Barrier(len(participants))

    def pay(participant_id: str) -> None:
        payment_barrier.wait(timeout=10)
        storage.mark_paid(room.room_id, participant_id)

    with ThreadPoolExecutor(max_workers=len(participants)) as executor:
        list(executor.map(pay, participants))

    paid_room = storage.get_room(room.room_id)
    assert paid_room is not None
    assert all(
        participant.is_paid
        for participant in paid_room.participants
        if participant.id in participants
    )


def test_router_keeps_explicit_memory_backend(monkeypatch, tmp_path) -> None:
    """STORAGE_BACKEND=memory оставляет доступным in-memory режим."""
    monkeypatch.setattr(settings, "storage_backend", "memory")
    monkeypatch.setattr(settings, "sqlite_path", str(tmp_path / "unused.db"))

    router = RoomStorageRouter()
    room = router.create_room("Алексей", PAYMENT_DETAILS)

    assert router.get_room(room.room_id) == room
    assert not (tmp_path / "unused.db").exists()


def test_seed_demo_does_not_reset_persisted_room_on_restart(tmp_path) -> None:
    """При старте DEMO не перезаписывается; force=True пересоздаёт демо-данные."""
    db_path = tmp_path / "rooms.db"
    storage = SQLiteRoomStorage(db_path)
    seeded = seed_demo_room(storage)
    storage.mark_paid(seeded.room_id, "p-anna")

    reopened_storage = SQLiteRoomStorage(db_path)
    restored = seed_demo_room(reopened_storage)
    anna = next(p for p in restored.participants if p.id == "p-anna")
    assert anna.is_paid is True

    reseeded = seed_demo_room(reopened_storage, force=True)
    assert all(participant.is_paid is False for participant in reseeded.participants)
