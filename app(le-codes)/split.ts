import type { Item, Person } from "../content/demo";

// Делит total копеек пропорционально весам методом наибольших остатков: сумма сходится ровно.
export const distribute = (total: number, weights: number[]): number[] => {
  const n = weights.length;
  if (n === 0) return [];
  let w = weights;
  let sum = w.reduce((a, b) => a + b, 0);
  if (sum === 0) {
    w = w.map(() => 1);
    sum = n;
  }
  const base = w.map((x) => Math.floor((total * x) / sum));
  let rest = total - base.reduce((a, b) => a + b, 0);
  const order = w
    .map((x, i) => ({ i, r: (total * x) % sum }))
    .sort((a, b) => b.r - a.r || a.i - b.i);
  for (let k = 0; rest > 0 && k < order.length; k++, rest--)
    base[order[k].i] += 1;
  return base;
};

export const subtotalOf = (items: Item[]): number =>
  items.reduce((s, r) => s + r.qty * r.price, 0);

export const totalsOf = (
  items: Item[],
  tipPercent: number,
  discount: number,
) => {
  const subtotal = subtotalOf(items);
  const tip = Math.round((subtotal * tipPercent) / 100);
  const disc = Math.max(0, Math.min(discount, subtotal + tip));
  return { subtotal, tip, discount: disc, total: subtotal + tip - disc };
};

export type Calc = {
  amounts: Record<string, number>;
  counts: Record<string, number>;
  subtotal: number;
  tip: number;
  discount: number;
  rounding: number;
  total: number;
  unassigned: number;
};

export const calc = (
  items: Item[],
  people: Person[],
  tipPercent: number,
  discountKop: number,
  mode: "exact" | "rub",
): Calc => {
  const ids = people.map((p) => p.id);
  const base: Record<string, number> = {};
  const counts: Record<string, number> = {};
  ids.forEach((id) => {
    base[id] = 0;
    counts[id] = 0;
  });
  let unassigned = 0;
  for (const it of items) {
    const who = it.assignedTo.filter((id) => ids.includes(id));
    if (who.length === 0) {
      unassigned++;
      continue;
    }
    const parts = distribute(
      it.qty * it.price,
      who.map(() => 1),
    );
    who.forEach((id, i) => {
      base[id] += parts[i];
      counts[id] += 1;
    });
  }
  const t = totalsOf(items, tipPercent, discountKop);
  const weights = ids.map((id) => base[id]);
  const tipParts = distribute(t.tip, weights);
  const discParts = distribute(t.discount, weights);
  const amounts: Record<string, number> = {};
  ids.forEach((id, i) => {
    amounts[id] = base[id] + tipParts[i] - discParts[i];
  });
  let rounding = 0;
  if (mode === "rub" && ids.length > 1) {
    const org = ids[0];
    let others = 0;
    for (const id of ids.slice(1)) {
      amounts[id] = Math.round(amounts[id] / 100) * 100;
      others += amounts[id];
    }
    const before = amounts[org];
    amounts[org] = t.total - others;
    rounding = amounts[org] - before;
  }
  return {
    amounts,
    counts,
    subtotal: t.subtotal,
    tip: t.tip,
    discount: t.discount,
    rounding,
    total: t.total,
    unassigned,
  };
};
