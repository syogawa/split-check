import { ReceiptItemCard } from "../components/ReceiptItemCard";
import { loadRoom, toggleItemClaim } from "../store/roomStore";

export async function fetchRoomView(roomCode: string, participantId: string) {
  const room = await loadRoom(roomCode);
  return {
    room,
    cards: room.items.map((item) =>
      ReceiptItemCard({
        item,
        isClaimed: item.claimed_by.includes(participantId),
        onToggle: (id) => toggleItemClaim(room.room_id, id, participantId),
      })
    ),
  };
}
