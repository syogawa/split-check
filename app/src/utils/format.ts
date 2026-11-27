export function formatRub(amount: number): string {
  return `${amount.toFixed(2)} ₽`;
}

export function normalizeRoomCode(code: string): string {
  return code.trim().toUpperCase();
}
