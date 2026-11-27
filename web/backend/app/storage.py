"""In-memory storage for FairSplit / SplitBill rooms."""

import secrets

from app.schemas import Participant, PaymentDetails, ReceiptItem, RoomState
from app.services.split import calculate_total_amount, recalculate_shares

# Алфавит без визуально похожих символов (0/O, 1/I)
_ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_ROOM_CODE_LENGTH = 6


class RoomNotFoundError(LookupError):
    """Исключение при обращении к несуществующей комнате."""


class ItemNotFoundError(LookupError):
    """Исключение при обращении к несуществующей позиции чека."""


class ParticipantNotFoundError(LookupError):
    """Исключение при обращении к несуществующему участнику комнаты."""


class InMemoryRoomStorage:
    """In-memory хранилище комнат с расчётом долей через app.services.split."""

    def __init__(self) -> None:
        self._rooms: dict[str, RoomState] = {}

    def _generate_room_id(self) -> str:
        """Генерирует уникальный короткий код комнаты (6 символов в верхнем регистре)."""
        while True:
            code = "".join(
                secrets.choice(_ROOM_CODE_ALPHABET) for _ in range(_ROOM_CODE_LENGTH)
            )
            if code not in self._rooms:
                return code

    @staticmethod
    def _normalize_room_id(room_id: str) -> str:
        """Нормализует код комнаты (убирает пробелы и приводит к верхнему регистру)."""
        return room_id.strip().upper()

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
    ) -> RoomState:
        """Создаёт новую комнату и сохраняет её в памяти."""
        room_id = self._generate_room_id()
        room = RoomState(
            room_id=room_id,
            owner_name=owner_name,
            payment_details=payment_details,
            items=[],
            participants=[],
            total_amount=0.0,
        )
        self._rooms[room_id] = room
        return room

    def get_room(self, room_id: str) -> RoomState | None:
        """Возвращает состояние комнаты по `room_id` или `None`, если не найдена."""
        room = self._rooms.get(self._normalize_room_id(room_id))
        if room is None:
            return None
        recalculate_shares(room.items, room.participants)
        return room

    def save_items(self, room_id: str, items: list[ReceiptItem]) -> RoomState:
        """Сохраняет распознанные позиции чека в комнату и обновляет общую сумму."""
        room = self._get_room_or_raise(room_id)
        room.items = list(items)
        room.total_amount = calculate_total_amount(room.items)
        for participant in room.participants:
            participant.is_paid = False
        recalculate_shares(room.items, room.participants)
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


storage = InMemoryRoomStorage()
