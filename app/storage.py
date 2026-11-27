"""In-memory storage for FairSplit rooms."""

from decimal import Decimal, ROUND_HALF_UP
import secrets

from app.schemas import Participant, PaymentDetails, ReceiptItem, RoomState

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
    """In-memory хранилище комнат на время хакатона.

    В продакшене может быть заменено на Redis или PostgreSQL без изменения
    сигнатур публичных методов.
    """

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
    def _to_kopecks(amount_rub: Decimal) -> int:
        """Переводит рубли в целое число копеек с банковским/арифметическим округлением."""
        return int((amount_rub * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    def _recalculate_shares(self, room: RoomState) -> None:
        """Пересчитывает total_owed для всех участников без потери копеек."""
        owed_kopecks: dict[str, int] = {p.id: 0 for p in room.participants}

        for item in room.items:
            if not item.claimed_by:
                continue

            item_total_rub = Decimal(str(item.price)) * Decimal(str(item.quantity))
            item_kopecks = self._to_kopecks(item_total_rub)
            claimants_count = len(item.claimed_by)
            base_share, remainder = divmod(item_kopecks, claimants_count)

            for idx, participant_id in enumerate(item.claimed_by):
                extra_kopeck = 1 if idx < remainder else 0
                owed_kopecks[participant_id] = (
                    owed_kopecks.get(participant_id, 0) + base_share + extra_kopeck
                )

        for participant in room.participants:
            kopecks = owed_kopecks.get(participant.id, 0)
            participant.total_owed = round(kopecks / 100, 2)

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
        self._recalculate_shares(room)
        return room

    def save_items(self, room_id: str, items: list[ReceiptItem]) -> RoomState:
        """Сохраняет распознанные позиции чека в комнату и обновляет общую сумму."""
        room = self._get_room_or_raise(room_id)
        room.items = list(items)

        total_rub = sum(
            (Decimal(str(item.price)) * Decimal(str(item.quantity)) for item in room.items),
            start=Decimal("0"),
        )
        room.total_amount = round(self._to_kopecks(total_rub) / 100, 2)
        for participant in room.participants:
            participant.is_paid = False
        self._recalculate_shares(room)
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

        self._recalculate_shares(room)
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
                f"Participant '{participant_id}' not found in room '{room_id}'"
            )

        participant.is_paid = True
        return room
