const rubFormatter = new Intl.NumberFormat("ru-RU", {
  style: "currency",
  currency: "RUB",
  minimumFractionDigits: 2,
});

export function formatRub(amount: number): string {
  return rubFormatter.format(Number.isFinite(amount) ? amount : 0);
}

/** Принимает как «12.5», так и «12,5» — для текстовых полей ввода. */
export function parseAmount(value: string): number {
  const normalized = value.replace(/\s/g, "").replace(",", ".");
  if (!normalized) {
    return NaN;
  }
  return Number(normalized);
}

export function normalizeRoomCode(code: string): string {
  return code.trim().toUpperCase();
}
