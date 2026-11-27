import { ReceiptItemDto } from "../api/client";
import { formatRub } from "../utils/format";

export interface ReceiptItemCardProps {
  item: ReceiptItemDto;
  isClaimed: boolean;
  onToggle: (itemId: string) => void;
}

export function ReceiptItemCard({ item, isClaimed, onToggle }: ReceiptItemCardProps) {
  return {
    id: item.id,
    title: item.name,
    subtitle: `${item.quantity} × ${formatRub(item.price)}`,
    total: formatRub(item.price * item.quantity),
    claimedCount: item.claimed_by.length,
    isClaimed,
    onPress: () => onToggle(item.id),
  };
}
