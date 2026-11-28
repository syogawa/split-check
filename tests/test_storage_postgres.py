"""Tests for the PostgreSQL room storage and its initial Alembic migration."""

import os
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
from alembic import command
from alembic.config import Config
from app.schemas import PaymentDetails, ReceiptItem
from app.storage import PostgresRoomStorage
from psycopg.rows import dict_row

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "web" / "backend"
ALEMBIC_INI = BACKEND_ROOT / "alembic.ini"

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


@pytest.fixture(scope="module")
def postgres_db_url() -> str:
    """Тестовая PostgreSQL-база задаётся через TEST_DATABASE_URL."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    return url


def test_postgres_migration_and_storage_reopen(
    postgres_db_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Миграция создаёт rooms; комната переживает пересоздание storage."""
    monkeypatch.setenv("TEST_DATABASE_URL", postgres_db_url)
    alembic_config = Config(str(ALEMBIC_INI))

    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")

    try:
        with (
            psycopg.connect(postgres_db_url, row_factory=dict_row) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute(
                """
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_name = 'rooms'
                """
            )
            columns = {
                row["column_name"]: row["data_type"] for row in cursor.fetchall()
            }

        assert columns == {
            "room_id": "text",
            "state_json": "jsonb",
            "updated_at": "timestamp with time zone",
        }

        first_storage = PostgresRoomStorage(postgres_db_url)
        room = first_storage.create_room("Алексей", PAYMENT_DETAILS)
        first_storage.save_items(
            room.room_id,
            [
                _item("i1", "Пицца", 100.0, 2.0),
                _item("i2", "Чай", 50.0),
            ],
        )
        first_storage.toggle_claim(room.room_id, "i1", "p1", "Анна")
        first_storage.toggle_claim(room.room_id, "i2", "p1", "Анна")
        first_storage.mark_paid(room.room_id, "p1")

        second_storage = PostgresRoomStorage(postgres_db_url)
        restored = second_storage.get_room(f"  {room.room_id.lower()} ")

        assert restored is not None
        assert restored.room_id == room.room_id
        assert restored.owner_name == "Алексей"
        assert restored.payment_details == PAYMENT_DETAILS
        assert restored.total_amount == 250.0

        items = {item.id: item for item in restored.items}
        assert items["i1"].claimed_by == ["p1"]
        assert items["i2"].claimed_by == ["p1"]

        participant = next(p for p in restored.participants if p.id == "p1")
        assert participant.name == "Анна"
        assert participant.total_owed == 250.0
        assert participant.is_paid is True
    finally:
        command.downgrade(alembic_config, "base")
