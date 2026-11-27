"""Receipt splitting math in integer kopecks."""

from decimal import Decimal, ROUND_HALF_UP

from app.schemas import Participant, ReceiptItem


def to_kopecks(amount_rub: Decimal) -> int:
    """Переводит рубли в целое число копеек с округлением до ближайшей копейки."""
    return int((amount_rub * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calculate_total_amount(items: list[ReceiptItem]) -> float:
    """Вычисляет общую сумму чека в рублях через точные копейки."""
    total_rub = sum(
        (Decimal(str(item.price)) * Decimal(str(item.quantity)) for item in items),
        start=Decimal("0"),
    )
    return round(to_kopecks(total_rub) / 100, 2)


def recalculate_shares(
    items: list[ReceiptItem],
    participants: list[Participant],
) -> None:
    """Пересчитывает total_owed для всех участников в копейках без потери остатка."""
    owed_kopecks: dict[str, int] = {p.id: 0 for p in participants}

    for item in items:
        if not item.claimed_by:
            continue

        item_total_rub = Decimal(str(item.price)) * Decimal(str(item.quantity))
        item_kopecks = to_kopecks(item_total_rub)
        claimants_count = len(item.claimed_by)
        base_share, remainder = divmod(item_kopecks, claimants_count)

        for idx, participant_id in enumerate(item.claimed_by):
            extra_kopeck = 1 if idx < remainder else 0
            owed_kopecks[participant_id] = (
                owed_kopecks.get(participant_id, 0) + base_share + extra_kopeck
            )

    for participant in participants:
        kopecks = owed_kopecks.get(participant.id, 0)
        participant.total_owed = round(kopecks / 100, 2)
