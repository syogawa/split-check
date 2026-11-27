"""In-memory storage for FairSplit rooms."""

from app.schemas import PaymentDetails, ReceiptItem, RoomState


class InMemoryRoomStorage:
    """Потокобезопасное/асинхронное in-memory хранилище комнат на время хакатона.

    В продакшене может быть заменено на Redis или PostgreSQL без изменения
    сигнатур публичных методов.
    """

    def __init__(self) -> None:
        self._rooms: dict[str, RoomState] = {}

    def create_room(
        self,
        owner_name: str,
        payment_details: PaymentDetails,
    ) -> RoomState:
        """Создаёт новую комнату и сохраняет её в памяти.

        TODO:
            1. Сгенерировать уникальный короткий `room_id` (например, 6-символьный
               буквенно-цифровой код через `secrets.token_urlsafe` / `random.choices`
               с проверкой коллизий в `self._rooms` или `str(uuid.uuid4())[:8]`).
            2. Создать объект `RoomState(room_id=..., owner_name=owner_name,
               payment_details=payment_details, items=[], participants=[], total_amount=0.0)`.
               При необходимости сразу добавить владельца в `participants` или
               создавать участников динамически при первом claim.
            3. Сохранить `self._rooms[room_id] = room`.
            4. Вернуть созданный `RoomState`.
        """
        raise NotImplementedError("TODO: Implement create_room")

    def get_room(self, room_id: str) -> RoomState | None:
        """Возвращает состояние комнаты по `room_id` или `None`, если не найдена.

        TODO:
            1. Получить комнату из `self._rooms.get(room_id)`.
            2. Если комната найдена, при необходимости пересчитать `total_owed`
               для каждого участника (или вынести пересчёт в отдельный helper-метод
               `_recalculate_shares(room)` и вызывать его при изменениях).
            3. Вернуть `RoomState` или `None`.
        """
        raise NotImplementedError("TODO: Implement get_room")

    def save_items(self, room_id: str, items: list[ReceiptItem]) -> RoomState:
        """Сохраняет распознанные позиции чека в комнату и обновляет общую сумму.

        TODO:
            1. Найти комнату по `room_id` в `self._rooms`; если не найдена —
               выбросить `KeyError` / кастомное исключение `RoomNotFoundError`.
            2. Заменить `room.items = items`.
            3. Посчитать `room.total_amount = round(sum(item.price for item in items), 2)`
               (уточнить, хранит ли `item.price` цену за всю позицию или за 1 шт. —
               рекомендуется хранить итоговую цену строки чека в `price`).
            4. Сбросить или пересчитать доли участников (`_recalculate_shares`).
            5. Вернуть обновлённый `RoomState`.
        """
        raise NotImplementedError("TODO: Implement save_items")

    def toggle_claim(
        self,
        room_id: str,
        item_id: str,
        participant_id: str,
        participant_name: str | None = None,
    ) -> RoomState:
        """Переключает отметку участника на позиции чека (claim / unclaim).

        TODO:
            1. Найти комнату по `room_id` (иначе `KeyError` / `RoomNotFoundError`).
            2. Найти позицию с `item.id == item_id` в `room.items`
               (иначе выбросить `ValueError` / `ItemNotFoundError`).
            3. Проверить, есть ли участник с `p.id == participant_id` в `room.participants`:
               - если нет, добавить нового `Participant(id=participant_id,
                 name=participant_name or participant_id, total_owed=0.0, is_paid=False)`.
               - если есть и передано `participant_name`, при желании обновить имя.
            4. Если `participant_id` уже присутствует в `item.claimed_by` — удалить его;
               иначе — добавить в `item.claimed_by`.
            5. Пересчитать `total_owed` для всех участников:
               для каждой позиции `item`, у которой `len(item.claimed_by) > 0`,
               добавить `item.price / len(item.claimed_by)` каждому отметившемуся
               участнику, затем округлить суммы до 2 знаков (`round(..., 2)`).
            6. Вернуть обновлённый `RoomState`.
        """
        raise NotImplementedError("TODO: Implement toggle_claim")

    def mark_paid(self, room_id: str, participant_id: str) -> RoomState:
        """Отмечает участника как оплатившего свою долю.

        TODO:
            1. Найти комнату по `room_id` (иначе `KeyError` / `RoomNotFoundError`).
            2. Найти участника с `p.id == participant_id` в `room.participants`
               (иначе выбросить `ValueError` / `ParticipantNotFoundError`).
            3. Установить `participant.is_paid = True`.
            4. Вернуть обновлённый `RoomState`.
        """
        raise NotImplementedError("TODO: Implement mark_paid")
