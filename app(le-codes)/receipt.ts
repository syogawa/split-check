import type { Item, Person } from "../content/demo";
import { profileName, profilePhone, profileSbp } from "./session";
import type { BillState, StoredBill, Recognized } from "./types";
import { calc } from "./split";

// Черновик текущего счёта (чек + комната).
export const merchant = signal("Новый чек");
export const items = signal<Item[]>([]);
export const rev = signal(0); // сигнал «позиции изменены на месте» (поля ввода не пересоздаются)
export const people = signal<Person[]>([]);
export const tipPercent = signal(10);
export const discount = signal(0);
export const roundMode = signal<"exact" | "rub">("exact");
export const roomCode = signal("");
export const paidIds = signal<string[]>([]);
export const payeeSbp = signal("");

const palette = [
  "#2F6FED",
  "#E8590C",
  "#9C36B5",
  "#D6336C",
  "#1098AD",
  "#74B816",
];
export const colorFor = (n: number) => palette[n % palette.length];

let seq = 0;
export const newId = (p: string) => `${p}${Date.now().toString(36)}${seq++}`;

const newCode = () => {
  const a = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  let s = "";
  for (let i = 0; i < 6; i++) s += a[Math.floor(Math.random() * a.length)];
  return s;
};

export const reset = () => {
  merchant.value = "Новый чек";
  items.value = [];
  people.value = [
    { id: "me", name: profileName.peek() || "Вы", color: "#0E9F6E" },
  ];
  tipPercent.value = 10;
  discount.value = 0;
  roundMode.value = "exact";
  roomCode.value = newCode();
  paidIds.value = [];
  payeeSbp.value = profileSbp.peek() || profilePhone.peek();
};

export const loadRecognized = (r: Recognized) => {
  merchant.value = r.merchant;
  items.value = r.items.map((i) => ({
    id: i.id ?? newId("i"),
    name: i.name,
    qty: i.qty,
    price: i.price,
    assignedTo: [],
  }));
};

export const loadState = (s: BillState, code: string) => {
  merchant.value = s.merchant;
  items.value = s.items.map((i) => ({ ...i }));
  people.value = s.people.map((p) => ({ ...p }));
  tipPercent.value = s.tip;
  discount.value = s.discount;
  roundMode.value = s.roundMode;
  roomCode.value = code;
  paidIds.value = [...s.paidIds];
  payeeSbp.value = s.sbp;
};

export const toState = (): BillState => ({
  merchant: merchant.value,
  items: items.value.map((i) => ({ ...i })),
  people: people.value.map((p) => ({ ...p })),
  tip: tipPercent.value,
  discount: discount.value,
  roundMode: roundMode.value,
  paidIds: paidIds.value,
  payee: people.value[0]?.name ?? "",
  sbp: payeeSbp.value,
});

export const R = {
  merchant,
  items,
  rev,
  people,
  tipPercent,
  discount,
  roundMode,
  roomCode,
  paidIds,
  payeeSbp,
  colorFor,
  newId,
  reset,
  loadRecognized,
  loadState,
  toState,
  toStored: (status: "active" | "closed" = "active") => toStored(status),
};

const two = (n: number) => String(n).padStart(2, "0");
export const toStored = (
  status: "active" | "closed" = "active",
): StoredBill => {
  const d = new Date();
  const c = calc(
    items.value,
    people.value,
    tipPercent.value,
    discount.value,
    roundMode.value,
  );
  return {
    id: roomCode.value,
    title: merchant.value,
    date: `Сегодня, ${two(d.getHours())}:${two(d.getMinutes())}`,
    total: c.total,
    status,
    people: people.value.length,
    paid: paidIds.value.length,
    state: toState(),
  };
};
