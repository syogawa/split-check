"""Seed script that creates a ready-to-use DEMO room with 4 cafe items and 3 participants."""

from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.schemas import PaymentDetails, ReceiptItem, RoomState
from app.storage import InMemoryRoomStorage, storage


def seed_demo_room(target_storage: InMemoryRoomStorage = storage) -> RoomState:
    """Создаёт или обновляет демо-комнату с кодом DEMO (4 позиции из кафе, 3 участника)."""
    demo_room = RoomState(
        room_id="DEMO",
        owner_name="Алексей",
        payment_details=PaymentDetails(
            recipient_name="Иван Иванович И.",
            personal_acc="40817810099910004312",
            bank_name="ПАО Сбербанк",
            bic="044525225",
            corresp_acc="30101810400000000225",
            purpose="Возврат долга по чеку DEMO (FairSplit)",
        ),
        items=[],
        participants=[],
        total_amount=0.0,
    )
    target_storage._rooms["DEMO"] = demo_room

    items = [
        ReceiptItem(id="demo-1", name="Пицца Маргарита", price=690.0, quantity=1.0),
        ReceiptItem(id="demo-2", name="Паста Карбонара", price=540.0, quantity=1.0),
        ReceiptItem(id="demo-3", name="Лимонад Маракуйя", price=280.0, quantity=2.0),
        ReceiptItem(id="demo-4", name="Чизкейк Нью-Йорк", price=420.0, quantity=1.0),
    ]
    target_storage.save_items("DEMO", items)

    target_storage.toggle_claim("DEMO", "demo-1", "p-anna", "Анна")
    target_storage.toggle_claim("DEMO", "demo-1", "p-boris", "Борис")
    target_storage.toggle_claim("DEMO", "demo-2", "p-boris", "Борис")
    target_storage.toggle_claim("DEMO", "demo-3", "p-anna", "Анна")
    target_storage.toggle_claim("DEMO", "demo-3", "p-viktor", "Виктор")
    target_storage.toggle_claim("DEMO", "demo-4", "p-viktor", "Виктор")

    room = target_storage.get_room("DEMO")
    assert room is not None
    return room


if __name__ == "__main__":
    seeded = seed_demo_room()
    print(f"Seeded room {seeded.room_id}: total={seeded.total_amount} RUB")
    for participant in seeded.participants:
        print(f" - {participant.name} ({participant.id}): {participant.total_owed} RUB")
