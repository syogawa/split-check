import {
  bills as demoBills,
  items as demoItems,
  people as demoPeople,
} from "../content/demo";
import { calc } from "./split";
import { mock, profileName, serverUrl } from "./session";
import { R } from "./receipt";
import type { BillState, StoredBill, Recognized } from "./types";

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

const demoReceipt: Recognized = {
  merchant: "Траттория Белла",
  items: demoItems.map((i) => ({ name: i.name, qty: i.qty, price: i.price })),
};

const codes = ["K7M2QP", "H3N8ZD", "S5W9TA", "B2R6LC", "C8V4XE"];
const seed = (): StoredBill[] =>
  demoBills.map((b, i) => {
    const ppl = demoPeople.slice(0, Math.max(2, Math.min(4, b.people)));
    const ids = ppl.map((p) => p.id);
    const paidIds =
      b.status === "closed" ? ids.slice(1) : ids.slice(1, 1 + b.paid);
    const state: BillState = {
      merchant: b.title,
      items: demoItems.map((it) => {
        const who = it.assignedTo.filter((id) => ids.includes(id));
        return { ...it, assignedTo: who.length ? who : ids };
      }),
      people: ppl,
      tip: 10,
      discount: 0,
      roundMode: "exact",
      paidIds,
      payee: "Анна",
      sbp: "",
    };
    const total =
      b.status === "active"
        ? calc(state.items, ppl, 10, 0, "exact").total
        : b.total;
    return {
      id: codes[i],
      title: b.title,
      date: b.date,
      total,
      status: b.status,
      people: b.people,
      paid: b.paid,
      state,
    };
  });

// Демо-счета и счета реального сервера хранятся отдельно, на устройстве.
const localBills = signal<StoredBill[]>(seed()).stored("mock.bills.v1");
const realBills = signal<StoredBill[]>([]).stored("real.bills.v1");
const store = () => (mock.peek() ? localBills : realBills);
const upsert = (sig: typeof localBills, bill: StoredBill) => {
  const rest = sig.peek();
  sig.value = rest.some((b) => b.id === bill.id)
    ? rest.map((b) => (b.id === bill.id ? bill : b))
    : [bill, ...rest];
};

// ───────── внешний REST API (FastAPI)
type Rec = Record<string, unknown>;
type Meta = {
  persons: Record<string, string>;
  items: string[];
  claims: string[];
};
const metas = signal<Record<string, Meta>>({}).stored("real.meta.v1");
const metaOf = (code: string): Meta => {
  const m = metas.peek()[code];
  return m
    ? { persons: { ...m.persons }, items: [...m.items], claims: [...m.claims] }
    : { persons: {}, items: [], claims: [] };
};
const setMeta = (code: string, m: Meta) => {
  metas.value = { ...metas.peek(), [code]: m };
};

export const baseUrl = (u: string): string => {
  let s = u.trim().replace(/\/+$/, "");
  if (s === "") s = "http://localhost:8000";
  if (!/^https?:\/\//i.test(s)) s = `http://${s}`;
  return s;
};

const str = (o: Rec | undefined, ...keys: string[]): string => {
  for (const k of keys) {
    const v = o?.[k];
    if ((typeof v === "string" && v !== "") || typeof v === "number")
      return String(v);
  }
  return "";
};
const num = (o: Rec | undefined, ...keys: string[]): number => {
  for (const k of keys) {
    const v = Number(o?.[k]);
    if (o?.[k] !== undefined && o?.[k] !== null && Number.isFinite(v)) return v;
  }
  return 0;
};

async function call(
  path: string,
  method: "GET" | "POST",
  payload?: Rec,
  form?: FormData,
  root?: string,
): Promise<Rec> {
  let res: FetchResponse;
  try {
    res = await fetch(`${root ?? baseUrl(serverUrl.peek())}/api/v1${path}`, {
      method,
      headers: payload
        ? { "Content-Type": "application/json", Accept: "application/json" }
        : { Accept: "application/json" },
      body: form ?? (payload ? JSON.stringify(payload) : undefined),
    });
  } catch {
    throw new Error("Нет связи с сервером. Проверьте адрес в профиле");
  }
  if (res.status < 200 || res.status >= 300) {
    let msg = `Ошибка сервера (${res.status})`;
    try {
      const j = res.json<Rec>();
      if (typeof j.detail === "string") msg = j.detail;
    } catch {
      /* тело не JSON */
    }
    throw new Error(msg);
  }
  try {
    return res.json<Rec>();
  } catch {
    return {};
  }
}

export const checkHealth = async (url: string): Promise<void> => {
  await call("/health", "GET", undefined, undefined, baseUrl(url));
};

const recognizeReal = async (photo: File | string): Promise<Recognized> => {
  if (typeof photo === "string")
    throw new Error("В реальном режиме нужен настоящий снимок чека");
  let code = R.roomCode.peek();
  if (!metas.peek()[code]) {
    const room = await call("/rooms", "POST", {
      title: "Новый чек",
      organizer: profileName.peek().trim() || "Организатор",
    });
    code = str(room, "code", "room_code", "room_id");
    if (code === "") throw new Error("Сервер не вернул код комнаты");
    const m = metaOf(code);
    const pid = str(room, "participant_id", "organizer_id");
    if (pid) m.persons.me = pid;
    setMeta(code, m);
    R.roomCode.value = code;
  }
  const form = new FormData();
  form.append("file", photo);
  const r = await call(`/rooms/${code}/receipt`, "POST", undefined, form);
  const raw = (
    Array.isArray(r.items)
      ? r.items
      : Array.isArray(r.positions)
        ? r.positions
        : []
  ) as Rec[];
  const items = raw
    .map((i) => {
      const kop = num(i, "price_kop", "price_kopecks", "price_cents");
      return {
        id: str(i, "id", "item_id") || undefined,
        name: str(i, "name", "title").trim(),
        qty: Math.max(1, Math.round(num(i, "qty", "quantity") || 1)),
        price: kop || Math.round(num(i, "price", "unit_price") * 100),
      };
    })
    .filter((i) => i.name !== "" && i.price > 0);
  if (items.length === 0)
    throw new Error("Сервер не нашёл позиции на фото. Снимите чек ещё раз");
  const m = metaOf(code);
  m.items = items.map((i) => i.id).filter((x): x is string => !!x);
  setMeta(code, m);
  return { merchant: str(r, "merchant", "title") || "Чек", items };
};

const syncReal = async (bill: StoredBill): Promise<StoredBill> => {
  const code = bill.id;
  if (!metas.peek()[code])
    throw new Error(
      "Эта комната не создана на сервере. Отсканируйте чек в реальном режиме",
    );
  const m = metaOf(code);
  for (const p of bill.state.people) {
    if (m.persons[p.id]) continue;
    const g = await call("/auth/guest", "POST", { name: p.name });
    const pid = str(g, "participant_id", "id");
    if (pid === "") throw new Error("Сервер не вернул номер участника");
    m.persons[p.id] = pid;
    setMeta(code, m);
  }
  for (const it of bill.state.items) {
    if (!m.items.includes(it.id)) continue;
    for (const who of it.assignedTo) {
      const key = `${it.id}:${who}`;
      if (m.claims.includes(key) || !m.persons[who]) continue;
      await call(`/rooms/${code}/claim`, "POST", {
        item_id: it.id,
        participant_id: m.persons[who],
      });
      m.claims.push(key);
      setMeta(code, m);
    }
  }
  upsert(realBills, bill);
  return bill;
};

export const api = {
  async recognize(photo: File | string): Promise<Recognized> {
    if (mock.peek()) {
      await sleep(2600);
      return demoReceipt;
    }
    return recognizeReal(photo);
  },
  async listBills(): Promise<StoredBill[]> {
    if (mock.peek()) await sleep(250);
    return store().peek();
  },
  async getBill(code: string): Promise<StoredBill> {
    const b = store()
      .peek()
      .find((x) => x.id === code);
    if (!b)
      throw new Error(
        mock.peek()
          ? "Комната не найдена. Проверьте код"
          : "Комната не найдена на этом устройстве",
      );
    return b;
  },
  async saveBill(bill: StoredBill): Promise<StoredBill> {
    if (mock.peek()) {
      upsert(localBills, bill);
      return bill;
    }
    return syncReal(bill);
  },
  async qr(code: string, personId: string): Promise<string | null> {
    if (mock.peek()) return null;
    const pid = metaOf(code).persons[personId];
    if (!pid) throw new Error("Участник не зарегистрирован на сервере");
    const r = await call(`/rooms/${code}/pay/${pid}`, "GET");
    const raw = str(r, "qr_base64", "qr_code").replace(/\s/g, "");
    if (raw === "") throw new Error("Сервер не вернул QR-код");
    return raw.startsWith("data:") ? raw : `data:image/png;base64,${raw}`;
  },
  async pay(code: string, personId: string): Promise<string[]> {
    const sig = store();
    const b = sig.peek().find((x) => x.id === code);
    if (!b) throw new Error("Счёт не найден");
    if (!mock.peek()) {
      const pid = metaOf(code).persons[personId];
      if (!pid) throw new Error("Участник не зарегистрирован на сервере");
      await call(`/rooms/${code}/pay/${pid}/confirm`, "POST", {});
    }
    const paidIds = b.state.paidIds.includes(personId)
      ? b.state.paidIds
      : [...b.state.paidIds, personId];
    upsert(sig, { ...b, paid: paidIds.length, state: { ...b.state, paidIds } });
    return paidIds;
  },
  async closeBill(code: string): Promise<void> {
    const sig = store();
    const b = sig.peek().find((x) => x.id === code);
    if (b) upsert(sig, { ...b, status: "closed" });
  },
};

export const billsRes = resource(() => api.listBills());
