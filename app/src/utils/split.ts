import type { ParticipantDto, ReceiptItemDto } from "../api/client";

/**
 * Делит totalKop копеек пропорционально весам методом наибольших остатков.
 * Гарантирует, что сумма частей равна totalKop без ошибок округления float.
 */
export function distributeKopecks(totalKop: number, weights: number[]): number[] {
  const n = weights.length;
  if (n === 0) {
    return [];
  }
  let w = weights;
  let sum = w.reduce((acc, val) => acc + val, 0);
  if (sum <= 0) {
    w = w.map(() => 1);
    sum = n;
  }

  const base = w.map((x) => Math.floor((totalKop * x) / sum));
  let remainder = totalKop - base.reduce((acc, val) => acc + val, 0);

  const order = w
    .map((x, idx) => ({ idx, rem: (totalKop * x) % sum }))
    .sort((a, b) => b.rem - a.rem || a.idx - b.idx);

  for (let i = 0; remainder > 0 && i < order.length; i++, remainder--) {
    base[order[i].idx] += 1;
  }
  return base;
}

export function toKopecks(rubles: number): number {
  if (!Number.isFinite(rubles) || rubles <= 0) {
    return 0;
  }
  return Math.round(rubles * 100);
}

export function fromKopecks(kopecks: number): number {
  return kopecks / 100;
}

export interface SplitResult {
  totalKopecks: number;
  amountsKopecks: Record<string, number>;
  roundingDeltaKopecks: number;
}

/**
 * Рассчитывает доли участников в целых копейках.
 * Поддерживает распределение поровну, по долям и по количеству (через повторы id в claimed_by).
 * При roundToRuble=true округляет доли гостей до целого рубля, а разницу относит на организатора (participants[0]).
 */
export function calculateRoomSplit(
  items: ReceiptItemDto[],
  participants: ParticipantDto[],
  roundToRuble: boolean
): SplitResult {
  const ids = participants.map((p) => p.id);
  const validIds = new Set(ids);
  const amountsKopecks: Record<string, number> = {};
  for (const id of ids) {
    amountsKopecks[id] = 0;
  }

  let totalKopecks = 0;
  for (const item of items) {
    const itemTotalKop = Math.round(toKopecks(item.price) * item.quantity);
    totalKopecks += itemTotalKop;

    const claims = item.claimed_by.filter((id) => validIds.has(id));
    if (claims.length === 0) {
      continue;
    }

    const countsById = new Map<string, number>();
    for (const id of claims) {
      countsById.set(id, (countsById.get(id) ?? 0) + 1);
    }
    const claimIds = Array.from(countsById.keys());
    const weights = claimIds.map((id) => countsById.get(id) ?? 1);
    const parts = distributeKopecks(itemTotalKop, weights);

    claimIds.forEach((id, idx) => {
      amountsKopecks[id] = (amountsKopecks[id] ?? 0) + parts[idx];
    });
  }

  let roundingDeltaKopecks = 0;
  if (roundToRuble && ids.length > 1) {
    const organizerId = ids[0];
    const assignedTotal = ids.reduce(
      (sum, id) => sum + (amountsKopecks[id] ?? 0),
      0
    );
    let othersSum = 0;
    for (const id of ids.slice(1)) {
      const rounded = Math.round((amountsKopecks[id] ?? 0) / 100) * 100;
      amountsKopecks[id] = rounded;
      othersSum += rounded;
    }
    const beforeOrganizer = amountsKopecks[organizerId] ?? 0;
    amountsKopecks[organizerId] = Math.max(0, assignedTotal - othersSum);
    roundingDeltaKopecks = amountsKopecks[organizerId] - beforeOrganizer;
  }

  return {
    totalKopecks,
    amountsKopecks,
    roundingDeltaKopecks,
  };
}
