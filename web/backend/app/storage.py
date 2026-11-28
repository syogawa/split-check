"""Room storage backends: PostgreSQL (primary), in-memory and local SQLite."""

from __future__ import annotations

import secrets
import sqlite3
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import ClassVar

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.config import settings
from app.schemas import Participant, PaymentDetails, ReceiptItem, RoomState
from app.services.split import calculate_total_amount, recalculate_shares

# Алфавит без визуально похожих символов (0/O, 1/I)
_ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_ROOM_CODE_LENGTH = 6


def _psycopg_dsn(url: str) -> str:
    """Приводит SQLAlchemy-URL PostgreSQL к DSN, понятному psycopg."""
    if url.startswith("postgresql+psycopg://"):
        return f"postgresql://{url[len('postgresql+psycopg://') :]}"
    if url.startswith("postgres://"):
        return f"postgresql://{url[len('postgres://') :]}"
    return url


class RoomNotFoundError(LookupError):
    """Исключение при обращении к несуществующей комнате."""


class ItemNotFoundError(LookupError):
    """Исключение при обращении к несуществующей позиции чека."""


class ParticipantNotFoundError(LookupError):
    """Исключение при обращении к несуществующему участнику комнаты."""


class OwnerOnlyError(PermissionError):
    """Исключение при попытке изменить чек не организатором комнаты."""


class BaseRoomStorage(ABC):
    """Общий интерфейс хранилища комнат."""

    @staticmethod
    def _normalize_room_id(room_id: str) -> str:
        """Нормализует код комнаты (убирает пробелы и приводит к верхнему регистру)."""
        return room_id.strip().upper()

    def _generate_room_id(self) -> str:
        """Генерирует короткий код комнаты (6 символов в верхнем регистре)."""
        return "".join(
            secrets.choice(_ROOM_CODE_ALPHABET) for _ in range(_ROOM_CODE_LENGTH)
        )

    def _with_normalized_id(self, room: RoomState) -> RoomState:
        """Возвращает комнату с нормализованным кодом."""
        normalized_id = self._normalize_room_id(room.room_id)
        if room.room_id == normalized_id:
            return room
        return room.model_copy(update={"room_id": normalized_id})

    @staticmethod
    def _new_participant_id(prefix: str) -> str:
        """Генерирует ID участника с префиксом owner или guest."""
        return f"{prefix}-{secrets.token_hex(4)}"

    @classmethod
    def _make_owner_participant(cls, owner_name: str) -> Participant:
        """Создаёт участника-организатора вместе с комнатой."""
        return Participant(
            id=cls._new_participant_id("owner"),
            name=owner_name,
            total_owed=0.0,
            is_paid=False,
        )

    @staticmethod
    def _validate_owner(room: RoomState, owner_participant_id: str) -> None:
        """Проверяет, что ID принадлежит организатору этой комнаты."""
        owner = next(
            (p for p in room.participants if p.id == owner_participant_id), None
        )
        if (
            owner is None
            or owner.name != room.owner_name
            or not owner.id.startswith("owner-")
        ):
            raise OwnerOnlyError("Only the room owner can edit receipt items")

    @staticmethod
    def _apply_items(room: RoomState, items: list[ReceiptItem]) -> None:
        """Заменяет позиции, убирая claim'ы несуществующих участников."""
        participant_ids = {participant.id for participant in room.participants}
        room.items = [
            item.model_copy(
                update={
                    "claimed_by": [
                        participant_id
                        for participant_id in item.claimed_by
                        if participant_id in participant_ids
                    ]
                }
            )
            for item in items
        ]
        room.total_amount = calculate_total_amount(room.items)
        for participant in room.participants:
            participant.is_paid = False
        recalculate_shares(room.items, room.participants)

    @abstractmethod
    def create_room(
        self,
        owner_name: str,
        payment_details: PaymentDetails,
        payment_url: str | None = None,
    ) -> RoomState:
        """Создаёт новую комнату вместе с участником-организатором."""

    @abstractmethod
    def upsert_room(self, room: RoomState) -> RoomState:
        """Создаёт или полностью заменяет комнату (используется демо-сидером)."""

    @abstractmethod
    def get_room(self, room_id: str) -> RoomState | None:
        """Возвращает состояние комнаты или None, если комната не найдена."""

    @abstractmethod
    def add_participant(self, room_id: str, name: str) -> Participant:
        """Создаёт участника в комнате сразу при входе гостя."""

    @abstractmethod
    def save_items(self, room_id: str, items: list[ReceiptItem]) -> RoomState:
        """Сохраняет позиции чека и пересчитывает сумму."""

    @abstractmethod
    def replace_items(
        self,
        room_id: str,
        owner_participant_id: str,
        items: list[ReceiptItem],
    ) -> RoomState:
        """Заменяет позиции чека по запросу организатора."""

    @abstractmethod
    def toggle_claim(
        self,
        room_id: str,
        item_id: str,
        participant_id: str,
        participant_name: str | None = None,
    ) -> RoomState:
        """Переключает отметку участника на позиции чека."""

    @abstractmethod
    def mark_paid(self, room_id: str, participant_id: str) -> RoomState:
        """Отмечает участника как оплатившего свою долю."""

    @abstractmethod
    def clear(self) -> None:
        """Удаляет все комнаты (для тестов и явного сброса)."""


class InMemoryRoomStorage(BaseRoomStorage):
    """In-memory хранилище комнат с расчётом долей через app.services.split."""

    def __init__(self) -> None:
        self._rooms: dict[str, RoomState] = {}

    def _get_room_or_raise(self, room_id: str) -> RoomState:
        normalized_id = self._normalize_room_id(room_id)
        room = self._rooms.get(normalized_id)
        if room is None:
            raise RoomNotFoundError(f"Room '{normalized_id}' not found")
        return room

    def create_room(
        self,
        owner_name: str,
        payment_details: PaymentDetails,
        payment_url: str | None = None,
    ) -> RoomState:
        """Создаёт новую комнату и сохраняет её в памяти."""
        while True:
            room_id = self._generate_room_id()
            if room_id not in self._rooms:
                break
        room = RoomState(
            room_id=room_id,
            owner_name=owner_name,
            payment_details=payment_details,
            items=[],
            participants=[self._make_owner_participant(owner_name)],
            total_amount=0.0,
            payment_url=payment_url,
        )
        self._rooms[room_id] = room
        return room

    def upsert_room(self, room: RoomState) -> RoomState:
        """Создаёт или заменяет комнату в памяти."""
        room = self._with_normalized_id(room)
        self._rooms[room.room_id] = room
        return room

    def get_room(self, room_id: str) -> RoomState | None:
        """Возвращает состояние комнаты по `room_id` или `None`, если не найдена."""
        room = self._rooms.get(self._normalize_room_id(room_id))
        if room is None:
            return None
        recalculate_shares(room.items, room.participants)
        return room

    def add_participant(self, room_id: str, name: str) -> Participant:
        """Добавляет гостя в комнату до первого выбора позиции."""
        room = self._get_room_or_raise(room_id)
        participant = Participant(
            id=self._new_participant_id("guest"),
            name=name.strip() or name,
            total_owed=0.0,
            is_paid=False,
        )
        room.participants.append(participant)
        recalculate_shares(room.items, room.participants)
        return participant

    def save_items(self, room_id: str, items: list[ReceiptItem]) -> RoomState:
        """Сохраняет распознанные позиции чека в комнату и обновляет общую сумму."""
        room = self._get_room_or_raise(room_id)
        room.items = list(items)
        room.total_amount = calculate_total_amount(room.items)
        for participant in room.participants:
            participant.is_paid = False
        recalculate_shares(room.items, room.participants)
        return room

    def replace_items(
        self,
        room_id: str,
        owner_participant_id: str,
        items: list[ReceiptItem],
    ) -> RoomState:
        """Заменяет позиции чека и сбрасывает некорректные claim'ы."""
        room = self._get_room_or_raise(room_id)
        self._validate_owner(room, owner_participant_id)
        self._apply_items(room, items)
        return room

    def toggle_claim(
        self,
        room_id: str,
        item_id: str,
        participant_id: str,
        participant_name: str | None = None,
    ) -> RoomState:
        """Переключает отметку участника на позиции чека (claim / unclaim)."""
        room = self._get_room_or_raise(room_id)

        target_item = next((item for item in room.items if item.id == item_id), None)
        if target_item is None:
            raise ItemNotFoundError(
                f"Receipt item '{item_id}' not found in room '{room.room_id}'"
            )

        participant = next(
            (p for p in room.participants if p.id == participant_id),
            None,
        )
        if participant is None:
            participant = Participant(
                id=participant_id,
                name=participant_name or participant_id,
                total_owed=0.0,
                is_paid=False,
            )
            room.participants.append(participant)
        elif participant_name:
            participant.name = participant_name

        previous_owed = {p.id: p.total_owed for p in room.participants}

        if participant_id in target_item.claimed_by:
            target_item.claimed_by.remove(participant_id)
        else:
            target_item.claimed_by.append(participant_id)

        recalculate_shares(room.items, room.participants)
        for p in room.participants:
            if p.total_owed != previous_owed.get(p.id, 0.0):
                p.is_paid = False
        return room

    def mark_paid(self, room_id: str, participant_id: str) -> RoomState:
        """Отмечает участника как оплатившего свою долю."""
        room = self._get_room_or_raise(room_id)
        participant = next(
            (p for p in room.participants if p.id == participant_id),
            None,
        )
        if participant is None:
            raise ParticipantNotFoundError(
                f"Participant '{participant_id}' not found in room '{room.room_id}'"
            )

        participant.is_paid = True
        return room

    def clear(self) -> None:
        """Удаляет все комнаты из памяти."""
        self._rooms.clear()


class SQLiteRoomStorage(BaseRoomStorage):
    """SQLite-хранилище комнат с транзакциями и защитой от потери обновлений."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._busy_timeout_ms = max(1_000, int(settings.sqlite_busy_timeout_ms))
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        """Открывает отдельное соединение для текущей операции."""
        connection = sqlite3.connect(
            self.db_path,
            timeout=self._busy_timeout_ms / 1000,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute(f"PRAGMA busy_timeout = {self._busy_timeout_ms}")
        return connection

    def _initialize(self) -> None:
        """Создаёт файл БД и таблицы при первом обращении."""
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = NORMAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS rooms (
                    room_id TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        finally:
            connection.close()

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """Открывает write-транзакцию с блокировкой на время чтения-изменения-записи."""
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
        except BaseException:
            connection.execute("ROLLBACK")
            raise
        else:
            connection.execute("COMMIT")
        finally:
            connection.close()

    @staticmethod
    def _fetch_room(
        connection: sqlite3.Connection,
        normalized_room_id: str,
    ) -> RoomState | None:
        row = connection.execute(
            "SELECT state_json FROM rooms WHERE room_id = ?",
            (normalized_room_id,),
        ).fetchone()
        if row is None:
            return None
        return RoomState.model_validate_json(row["state_json"])

    def _get_room_or_raise(
        self,
        connection: sqlite3.Connection,
        room_id: str,
    ) -> RoomState:
        normalized_id = self._normalize_room_id(room_id)
        room = self._fetch_room(connection, normalized_id)
        if room is None:
            raise RoomNotFoundError(f"Room '{normalized_id}' not found")
        return room

    @staticmethod
    def _save_room(connection: sqlite3.Connection, room: RoomState) -> None:
        connection.execute(
            """
            INSERT INTO rooms (room_id, state_json, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(room_id) DO UPDATE SET
                state_json = excluded.state_json,
                updated_at = CURRENT_TIMESTAMP
            """,
            (room.room_id, room.model_dump_json()),
        )

    def create_room(
        self,
        owner_name: str,
        payment_details: PaymentDetails,
        payment_url: str | None = None,
    ) -> RoomState:
        """Создаёт комнату с уникальным кодом в транзакции."""
        while True:
            room = RoomState(
                room_id=self._generate_room_id(),
                owner_name=owner_name,
                payment_details=payment_details,
                items=[],
                participants=[self._make_owner_participant(owner_name)],
                total_amount=0.0,
                payment_url=payment_url,
            )
            with self._transaction() as connection:
                exists = connection.execute(
                    "SELECT 1 FROM rooms WHERE room_id = ?",
                    (room.room_id,),
                ).fetchone()
                if exists is None:
                    self._save_room(connection, room)
                    return room

    def upsert_room(self, room: RoomState) -> RoomState:
        """Создаёт или заменяет комнату в БД."""
        room = self._with_normalized_id(room)
        with self._transaction() as connection:
            self._save_room(connection, room)
        return room

    def get_room(self, room_id: str) -> RoomState | None:
        """Возвращает комнату из БД или None, если она не найдена."""
        connection = self._connect()
        try:
            room = self._fetch_room(
                connection,
                self._normalize_room_id(room_id),
            )
        finally:
            connection.close()

        if room is None:
            return None
        recalculate_shares(room.items, room.participants)
        return room

    def add_participant(self, room_id: str, name: str) -> Participant:
        """Атомарно добавляет гостя в комнату."""
        with self._transaction() as connection:
            room = self._get_room_or_raise(connection, room_id)
            participant = Participant(
                id=self._new_participant_id("guest"),
                name=name.strip() or name,
                total_owed=0.0,
                is_paid=False,
            )
            room.participants.append(participant)
            recalculate_shares(room.items, room.participants)
            self._save_room(connection, room)
            return participant

    def save_items(self, room_id: str, items: list[ReceiptItem]) -> RoomState:
        """Атомарно сохраняет позиции чека и пересчитывает сумму."""
        with self._transaction() as connection:
            room = self._get_room_or_raise(connection, room_id)
            room.items = list(items)
            room.total_amount = calculate_total_amount(room.items)
            for participant in room.participants:
                participant.is_paid = False
            recalculate_shares(room.items, room.participants)
            self._save_room(connection, room)
            return room

    def replace_items(
        self,
        room_id: str,
        owner_participant_id: str,
        items: list[ReceiptItem],
    ) -> RoomState:
        """Атомарно заменяет позиции чека по запросу организатора."""
        with self._transaction() as connection:
            room = self._get_room_or_raise(connection, room_id)
            self._validate_owner(room, owner_participant_id)
            self._apply_items(room, items)
            self._save_room(connection, room)
            return room

    def toggle_claim(
        self,
        room_id: str,
        item_id: str,
        participant_id: str,
        participant_name: str | None = None,
    ) -> RoomState:
        """Атомарно переключает отметку участника на позиции чека."""
        with self._transaction() as connection:
            room = self._get_room_or_raise(connection, room_id)

            target_item = next(
                (item for item in room.items if item.id == item_id), None
            )
            if target_item is None:
                raise ItemNotFoundError(
                    f"Receipt item '{item_id}' not found in room '{room.room_id}'"
                )

            participant = next(
                (p for p in room.participants if p.id == participant_id),
                None,
            )
            if participant is None:
                participant = Participant(
                    id=participant_id,
                    name=participant_name or participant_id,
                    total_owed=0.0,
                    is_paid=False,
                )
                room.participants.append(participant)
            elif participant_name:
                participant.name = participant_name

            previous_owed = {p.id: p.total_owed for p in room.participants}

            if participant_id in target_item.claimed_by:
                target_item.claimed_by.remove(participant_id)
            else:
                target_item.claimed_by.append(participant_id)

            recalculate_shares(room.items, room.participants)
            for p in room.participants:
                if p.total_owed != previous_owed.get(p.id, 0.0):
                    p.is_paid = False

            self._save_room(connection, room)
            return room

    def mark_paid(self, room_id: str, participant_id: str) -> RoomState:
        """Атомарно отмечает участника как оплатившего свою долю."""
        with self._transaction() as connection:
            room = self._get_room_or_raise(connection, room_id)
            participant = next(
                (p for p in room.participants if p.id == participant_id),
                None,
            )
            if participant is None:
                raise ParticipantNotFoundError(
                    f"Participant '{participant_id}' not found in room '{room.room_id}'"
                )

            participant.is_paid = True
            self._save_room(connection, room)
            return room

    def clear(self) -> None:
        """Удаляет все комнаты из БД."""
        with self._transaction() as connection:
            connection.execute("DELETE FROM rooms")


class PostgresRoomStorage(BaseRoomStorage):
    """PostgreSQL-хранилище: весь RoomState хранится в одном JSONB-поле."""

    def __init__(self, dsn: str) -> None:
        self.dsn = _psycopg_dsn(dsn)

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self.dsn, row_factory=dict_row)

    @contextmanager
    def _transaction(self) -> Iterator[psycopg.Connection]:
        with self._connect() as connection, connection.transaction():
            yield connection

    @staticmethod
    def _fetch_room(
        cursor: psycopg.Cursor,
        normalized_room_id: str,
        *,
        for_update: bool = False,
    ) -> RoomState | None:
        query = "SELECT state_json FROM rooms WHERE room_id = %s"
        if for_update:
            query += " FOR UPDATE"
        cursor.execute(query, (normalized_room_id,))
        row = cursor.fetchone()
        if row is None:
            return None
        return RoomState.model_validate(row["state_json"])

    def _get_room_or_raise(
        self,
        cursor: psycopg.Cursor,
        room_id: str,
        *,
        for_update: bool = False,
    ) -> RoomState:
        normalized_id = self._normalize_room_id(room_id)
        room = self._fetch_room(cursor, normalized_id, for_update=for_update)
        if room is None:
            raise RoomNotFoundError(f"Room '{normalized_id}' not found")
        return room

    @staticmethod
    def _save_room(cursor: psycopg.Cursor, room: RoomState) -> None:
        cursor.execute(
            """
            INSERT INTO rooms (room_id, state_json, updated_at)
            VALUES (%s, %s::jsonb, NOW())
            ON CONFLICT (room_id) DO UPDATE SET
                state_json = EXCLUDED.state_json,
                updated_at = NOW()
            """,
            (room.room_id, Jsonb(room.model_dump(mode="json"))),
        )

    def create_room(
        self,
        owner_name: str,
        payment_details: PaymentDetails,
        payment_url: str | None = None,
    ) -> RoomState:
        """Создаёт комнату с уникальным кодом в PostgreSQL."""
        while True:
            room = RoomState(
                room_id=self._generate_room_id(),
                owner_name=owner_name,
                payment_details=payment_details,
                items=[],
                participants=[self._make_owner_participant(owner_name)],
                total_amount=0.0,
                payment_url=payment_url,
            )
            with self._transaction() as connection, connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO rooms (room_id, state_json, updated_at)
                    VALUES (%s, %s::jsonb, NOW())
                    ON CONFLICT (room_id) DO NOTHING
                    RETURNING room_id
                    """,
                    (room.room_id, Jsonb(room.model_dump(mode="json"))),
                )
                if cursor.fetchone() is not None:
                    return room

    def upsert_room(self, room: RoomState) -> RoomState:
        room = self._with_normalized_id(room)
        with self._transaction() as connection, connection.cursor() as cursor:
            self._save_room(cursor, room)
        return room

    def get_room(self, room_id: str) -> RoomState | None:
        with self._connect() as connection, connection.cursor() as cursor:
            room = self._fetch_room(cursor, self._normalize_room_id(room_id))
        if room is None:
            return None
        recalculate_shares(room.items, room.participants)
        return room

    def add_participant(self, room_id: str, name: str) -> Participant:
        with self._transaction() as connection, connection.cursor() as cursor:
            room = self._get_room_or_raise(cursor, room_id, for_update=True)
            participant = Participant(
                id=self._new_participant_id("guest"),
                name=name.strip() or name,
                total_owed=0.0,
                is_paid=False,
            )
            room.participants.append(participant)
            recalculate_shares(room.items, room.participants)
            self._save_room(cursor, room)
            return participant

    def save_items(self, room_id: str, items: list[ReceiptItem]) -> RoomState:
        with self._transaction() as connection, connection.cursor() as cursor:
            room = self._get_room_or_raise(cursor, room_id, for_update=True)
            room.items = list(items)
            room.total_amount = calculate_total_amount(room.items)
            for participant in room.participants:
                participant.is_paid = False
            recalculate_shares(room.items, room.participants)
            self._save_room(cursor, room)
            return room

    def replace_items(
        self,
        room_id: str,
        owner_participant_id: str,
        items: list[ReceiptItem],
    ) -> RoomState:
        with self._transaction() as connection, connection.cursor() as cursor:
            room = self._get_room_or_raise(cursor, room_id, for_update=True)
            self._validate_owner(room, owner_participant_id)
            self._apply_items(room, items)
            self._save_room(cursor, room)
            return room

    def toggle_claim(
        self,
        room_id: str,
        item_id: str,
        participant_id: str,
        participant_name: str | None = None,
    ) -> RoomState:
        with self._transaction() as connection, connection.cursor() as cursor:
            room = self._get_room_or_raise(cursor, room_id, for_update=True)

            target_item = next(
                (item for item in room.items if item.id == item_id), None
            )
            if target_item is None:
                raise ItemNotFoundError(
                    f"Receipt item '{item_id}' not found in room '{room.room_id}'"
                )

            participant = next(
                (p for p in room.participants if p.id == participant_id),
                None,
            )
            if participant is None:
                participant = Participant(
                    id=participant_id,
                    name=participant_name or participant_id,
                    total_owed=0.0,
                    is_paid=False,
                )
                room.participants.append(participant)
            elif participant_name:
                participant.name = participant_name

            previous_owed = {p.id: p.total_owed for p in room.participants}

            if participant_id in target_item.claimed_by:
                target_item.claimed_by.remove(participant_id)
            else:
                target_item.claimed_by.append(participant_id)

            recalculate_shares(room.items, room.participants)
            for p in room.participants:
                if p.total_owed != previous_owed.get(p.id, 0.0):
                    p.is_paid = False

            self._save_room(cursor, room)
            return room

    def mark_paid(self, room_id: str, participant_id: str) -> RoomState:
        with self._transaction() as connection, connection.cursor() as cursor:
            room = self._get_room_or_raise(cursor, room_id, for_update=True)
            participant = next(
                (p for p in room.participants if p.id == participant_id),
                None,
            )
            if participant is None:
                raise ParticipantNotFoundError(
                    f"Participant '{participant_id}' not found in room '{room.room_id}'"
                )

            participant.is_paid = True
            self._save_room(cursor, room)
            return room

    def clear(self) -> None:
        with self._transaction() as connection, connection.cursor() as cursor:
            cursor.execute("DELETE FROM rooms")


class _NoOpRoomsCompat:
    """Совместимость со старым `storage._rooms.clear()` для postgres-_backend'а.

    Тесты переключают `STORAGE_BACKEND` на local/memory сразу после вызова, поэтому
    реальная очистка БД здесь не требуется. Явная очистка — через `storage.clear()`.
    """

    def clear(self) -> None:
        return None


class _SQLiteRoomsCompat:
    """Совместимость со старым тестовым сбросом `storage._rooms.clear()`."""

    def __init__(self, storage: SQLiteRoomStorage) -> None:
        self._storage = storage

    def clear(self) -> None:
        self._storage.clear()


class RoomStorageRouter(BaseRoomStorage):
    """Выбирает postgres, in-memory или SQLite backend по STORAGE_BACKEND."""

    _MEMORY_BACKENDS: ClassVar[set[str]] = {"memory", "inmemory", "in-memory"}
    _SQLITE_BACKENDS: ClassVar[set[str]] = {"sqlite", "local"}
    _POSTGRES_BACKENDS: ClassVar[set[str]] = {"postgres", "postgresql"}

    def __init__(self) -> None:
        self._memory = InMemoryRoomStorage()
        self._sqlite: SQLiteRoomStorage | None = None
        self._sqlite_path: str | None = None
        self._postgres: PostgresRoomStorage | None = None
        self._postgres_dsn: str | None = None

    @property
    def backend(self) -> str:
        """Текущий backend комнат из настроек."""
        return settings.storage_backend.strip().lower()

    def _active(self) -> BaseRoomStorage:
        """Возвращает активный backend, создавая адаптер при необходимости."""
        backend = self.backend
        if backend in self._MEMORY_BACKENDS:
            return self._memory
        if backend in self._SQLITE_BACKENDS:
            path = settings.sqlite_path
            if self._sqlite is None or self._sqlite_path != path:
                self._sqlite = SQLiteRoomStorage(path)
                self._sqlite_path = path
            return self._sqlite
        if backend in self._POSTGRES_BACKENDS:
            dsn = settings.database_url
            if self._postgres is None or self._postgres_dsn != dsn:
                self._postgres = PostgresRoomStorage(dsn)
                self._postgres_dsn = dsn
            return self._postgres
        raise ValueError(
            f"Unsupported STORAGE_BACKEND '{backend}': "
            "expected postgres, sqlite, local or memory"
        )

    @property
    def _rooms(self) -> object:
        """Совместимость со старым тестовым сбросом `storage._rooms.clear()`."""
        backend = self.backend
        if backend in self._POSTGRES_BACKENDS:
            return _NoOpRoomsCompat()
        if backend in self._MEMORY_BACKENDS:
            return self._memory._rooms
        return _SQLiteRoomsCompat(self._active())

    def create_room(
        self,
        owner_name: str,
        payment_details: PaymentDetails,
        payment_url: str | None = None,
    ) -> RoomState:
        return self._active().create_room(owner_name, payment_details, payment_url)

    def upsert_room(self, room: RoomState) -> RoomState:
        return self._active().upsert_room(room)

    def get_room(self, room_id: str) -> RoomState | None:
        return self._active().get_room(room_id)

    def add_participant(self, room_id: str, name: str) -> Participant:
        return self._active().add_participant(room_id, name)

    def save_items(self, room_id: str, items: list[ReceiptItem]) -> RoomState:
        return self._active().save_items(room_id, items)

    def replace_items(
        self,
        room_id: str,
        owner_participant_id: str,
        items: list[ReceiptItem],
    ) -> RoomState:
        return self._active().replace_items(room_id, owner_participant_id, items)

    def toggle_claim(
        self,
        room_id: str,
        item_id: str,
        participant_id: str,
        participant_name: str | None = None,
    ) -> RoomState:
        return self._active().toggle_claim(
            room_id,
            item_id,
            participant_id,
            participant_name,
        )

    def mark_paid(self, room_id: str, participant_id: str) -> RoomState:
        return self._active().mark_paid(room_id, participant_id)

    def clear(self) -> None:
        self._active().clear()


storage = RoomStorageRouter()
