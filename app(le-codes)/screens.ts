import { tabs } from "../tabs";
import type { Bill } from "../content/demo";
import {
  View as OnboardingView,
  type Data as OnboardingData,
} from "../views/onboarding";
import { View as HomeView, type Data as HomeData } from "../views/home";
import { View as HistoryView } from "../views/history";
import {
  View as SettingsView,
  type Data as SettingsData,
} from "../views/settings";
import { View as CameraView, type Data as CameraData } from "../views/camera";
import {
  View as ProcessingView,
  type Data as ProcessingData,
} from "../views/processing";
import { View as EditorView } from "../views/receipt-editor";
import { View as ParticipantsView } from "../views/participants";
import { View as AssignView } from "../views/assign-items";
import { View as SummaryView } from "../views/summary";
import {
  View as PaymentView,
  type Data as PaymentData,
} from "../views/payment";
import { api, billsRes, baseUrl, checkHealth } from "./api";
import { R } from "./receipt";
import {
  mock,
  onboarded,
  profileName,
  profilePhone,
  profileSbp,
  serverUrl,
  signOut,
} from "./session";
import { calc, totalsOf } from "./split";
import { parseMoney, parseQty } from "./money";
import { isContact, isSbpLink } from "./validation";
import { rub } from "../ui/kit";
import type { StoredBill } from "./types";

const msgOf = (e: unknown, fallback: string) =>
  e instanceof Error && e.message ? e.message : fallback;

const toBill = (b: StoredBill): Bill => ({
  id: b.id,
  title: b.title,
  date: b.date,
  total: b.total,
  status: b.status,
  people: b.people,
  paid: b.paid,
  icon: assetIcon("tabler:receipt-2"),
});
const billsOf = (
  r: Loaded<StoredBill[]>,
  status: "active" | "closed",
): Loaded<Bill[]> =>
  r.state === "ready"
    ? {
        state: "ready",
        data: r.data.filter((b) => b.status === status).map(toBill),
      }
    : r;

const unpaidSum = (b: StoredBill): number => {
  const c = calc(
    b.state.items,
    b.state.people,
    b.state.tip,
    b.state.discount,
    b.state.roundMode,
  );
  return b.state.people
    .filter((p) => p.id !== "me" && !b.state.paidIds.includes(p.id))
    .reduce((s, p) => s + (c.amounts[p.id] ?? 0), 0);
};

// Ссылка для друзей: гостевая страница комнаты на вашем сервере (в демо — комната DEMO).
const shareLink = () =>
  `${baseUrl(serverUrl.value)}/r/${mock.value ? "DEMO" : R.roomCode.value}`;

const openStored = (b: StoredBill) => {
  R.loadState(b.state, b.id);
  Router.push(paymentScreen());
};
const openBillById = (id: string) => {
  const r = billsRes.peek();
  const b = r.state === "ready" ? r.data.find((x) => x.id === id) : undefined;
  if (b) openStored(b);
};

// ───────── вход
export const onboardingScreen = () => {
  const data = signal<OnboardingData>({
    name: profileName.peek(),
    contact: profileSbp.peek() || profilePhone.peek(),
    saving: false,
    error: null,
  });
  const enter = () => {
    onboarded.value = true;
    Router.replace(mainTabs());
  };
  return OnboardingView(data, {
    submit: (v) => {
      const name = v.name.trim();
      const contact = v.contact.trim();
      if (name === "") {
        data.value = { name, contact, saving: false, error: "Как вас зовут?" };
        return;
      }
      if (!isContact(contact)) {
        data.value = {
          name,
          contact,
          saving: false,
          error: "Укажите телефон в формате +7 900 000-00-00 или ссылку СБП",
        };
        return;
      }
      profileName.value = name;
      if (isSbpLink(contact)) {
        profileSbp.value = contact;
        profilePhone.value = "";
      } else {
        profilePhone.value = contact;
        profileSbp.value = "";
      }
      enter();
    },
    skip: () => {
      if (profileName.peek() === "") profileName.value = "Вы";
      enter();
    },
  });
};

// ───────── главная
export const homeScreen = () => {
  const joinOpen = signal(false);
  const joinError = signal<string | null>(null);
  const joining = signal(false);
  const data = computed<HomeData>(() => {
    const r = billsRes.value;
    return {
      name: profileName.value || "друг",
      owedToYou:
        r.state === "ready"
          ? r.data
              .filter((b) => b.status === "active")
              .reduce((s, b) => s + unpaidSum(b), 0)
          : 0,
      bills: billsOf(r, "active"),
      joinOpen: joinOpen.value,
      joinError: joinError.value,
      joining: joining.value,
    };
  });
  const screen = HomeView(data, {
    scan: () => {
      R.reset();
      Router.push(cameraScreen());
    },
    openJoin: () => {
      joinError.value = null;
      joinOpen.value = true;
    },
    closeJoin: () => {
      joinOpen.value = false;
    },
    join: async (code) => {
      const c = code.trim().toUpperCase();
      if (c.length < 4) {
        joinError.value = "Введите код комнаты";
        return;
      }
      if (joining.peek()) return;
      joining.value = true;
      try {
        const b = await api.getBill(c);
        joinOpen.value = false;
        openStored(b);
      } catch (e) {
        joinError.value = msgOf(e, "Не удалось найти комнату");
      } finally {
        joining.value = false;
      }
    },
    openBill: openBillById,
    retry: () => billsRes.reload(),
  });
  screen.onOpen(() => billsRes.reload());
  return screen;
};

export const historyScreen = () =>
  HistoryView(
    computed(() => {
      const r = billsRes.value;
      const b = billsOf(r, "closed");
      return {
        bills: b,
        totalSpent:
          b.state === "ready" ? b.data.reduce((s, x) => s + x.total, 0) : 0,
      };
    }),
    { openBill: openBillById, retry: () => billsRes.reload() },
  );

// ───────── профиль
export const settingsScreen = () => {
  const saved = signal(false);
  const checking = signal(false);
  const check = signal<{ ok: boolean; text: string } | null>(null);
  const data = computed<SettingsData>(() => ({
    name: profileName.value,
    phone: profilePhone.value,
    sbp: profileSbp.value,
    mock: mock.value,
    serverUrl: serverUrl.value,
    saved: saved.value,
    saving: false,
    checking: checking.value,
    check: check.value,
  }));
  return SettingsView(data, {
    save: (v) => {
      profileName.value = v.name.trim() || profileName.peek();
      profilePhone.value = v.phone.trim();
      profileSbp.value = v.sbp.trim();
      serverUrl.value = baseUrl(v.serverUrl);
      saved.value = true;
      setTimeout(() => {
        saved.value = false;
      }, 2000);
    },
    checkConnection: async (url) => {
      if (checking.peek()) return;
      serverUrl.value = baseUrl(url);
      checking.value = true;
      check.value = null;
      try {
        await checkHealth(url);
        check.value = { ok: true, text: "Соединение установлено" };
      } catch (e) {
        check.value = { ok: false, text: msgOf(e, "Не удалось подключиться") };
      } finally {
        checking.value = false;
      }
    },
    setMock: (on) => {
      mock.value = on;
      billsRes.reload();
      toast(on ? "Демо-режим включён" : "Работаем с вашим сервером");
    },
    signOut: () => {
      signOut();
      Router.replace(onboardingScreen());
    },
  });
};

// ───────── камера
const cameraScreen = () => {
  const data = signal<CameraData>({
    photo: null,
    sending: false,
    refused: null,
  });
  const set = (photo: File | string | null) => {
    data.value = { photo, sending: false, refused: null };
  };
  const pick = async () => {
    const f = await openFilePicker({ accept: "image/*" });
    if (f) set(f);
  };
  return CameraView(data, {
    back: () => Router.pop(),
    shoot: async () => {
      if (mock.peek()) set("images/receipt.jpg");
      else await pick();
    },
    pickGallery: pick,
    retake: () => set(null),
    send: () => {
      const p = data.peek().photo;
      if (p) Router.push(processingScreen(p));
    },
  });
};

// ───────── распознавание: фото уходит одним запросом, прогресс — оценка ожидания
const processingScreen = (photo: File | string) => {
  const data = signal<ProcessingData>({
    progress: 5,
    stage: "Загружаем фото",
    failed: null,
  });
  let alive = true;
  let done = false;
  const tick = () => {
    if (!alive || done) return;
    const d = data.peek();
    const p = Math.min(92, d.progress + (92 - d.progress) * 0.08 + 1);
    data.value = {
      ...d,
      progress: p,
      stage: p < 25 ? "Загружаем фото" : "Распознаём позиции и цены",
    };
    setTimeout(tick, 300);
  };
  const run = async () => {
    done = false;
    data.value = { progress: 5, stage: "Загружаем фото", failed: null };
    setTimeout(tick, 300);
    try {
      const r = await api.recognize(photo);
      done = true;
      if (!alive) return;
      data.value = { progress: 100, stage: "Готово", failed: null };
      R.loadRecognized(r);
      Router.replace(editorScreen());
    } catch (e) {
      done = true;
      if (alive)
        data.value = {
          ...data.peek(),
          failed: {
            message: msgOf(
              e,
              "Не удалось прочитать чек. Попробуйте снять ещё раз",
            ),
            offline: false,
          },
        };
    }
  };
  const screen = ProcessingView(data, {
    cancel: () => {
      alive = false;
      Router.pop();
    },
    retry: run,
  });
  screen.onClose(() => {
    alive = false;
  });
  void run();
  return screen;
};

// ───────── правка чека
const editorScreen = () => {
  const error = signal<string | null>(null);
  const data = computed(() => {
    R.rev.value;
    const its = R.items.value;
    const t = totalsOf(its, R.tipPercent.value, R.discount.value);
    return {
      merchant: R.merchant.value,
      items: its,
      tipPercent: R.tipPercent.value,
      discount: R.discount.value,
      subtotal: t.subtotal,
      total: t.total,
      error: error.value,
    };
  });
  const touch = () => {
    R.rev.value = R.rev.peek() + 1;
    error.value = null;
  };
  return EditorView(data, {
    back: () => Router.pop(),
    updateItem: (id, patch) => {
      const it = R.items.peek().find((x) => x.id === id);
      if (!it) return;
      if (patch.name !== undefined) it.name = patch.name;
      if (patch.qty !== undefined) it.qty = parseQty(patch.qty);
      if (patch.price !== undefined) it.price = parseMoney(patch.price);
      touch();
    },
    addItem: () => {
      R.items.value = [
        ...R.items.peek(),
        { id: R.newId("i"), name: "", qty: 1, price: 0, assignedTo: [] },
      ];
      error.value = null;
    },
    removeItem: (id) => {
      R.items.value = R.items.peek().filter((x) => x.id !== id);
      error.value = null;
    },
    setTip: (p) => {
      R.tipPercent.value = p;
    },
    setDiscount: (v) => {
      R.discount.value = parseMoney(v);
    },
    next: () => {
      const its = R.items.peek();
      if (its.length === 0) {
        error.value = "Добавьте хотя бы одну позицию";
        return;
      }
      if (its.some((i) => i.name.trim() === "" || i.qty < 1 || i.price <= 0)) {
        error.value = "У каждой позиции нужны название, количество и цена";
        return;
      }
      Router.push(participantsScreen());
    },
  });
};

// ───────── участники
const participantsScreen = () => {
  const error = signal<string | null>(null);
  const data = computed(() => ({
    people: R.people.value,
    roomCode: R.roomCode.value,
    link: shareLink(),
    error: error.value,
  }));
  return ParticipantsView(data, {
    back: () => Router.pop(),
    add: (name) => {
      const n = name.trim();
      if (n === "") {
        error.value = "Введите имя участника";
        return;
      }
      const list = R.people.peek();
      if (list.some((p) => p.name.toLowerCase() === n.toLowerCase())) {
        error.value = "Такой участник уже есть";
        return;
      }
      R.people.value = [
        ...list,
        { id: R.newId("p"), name: n, color: R.colorFor(list.length) },
      ];
      error.value = null;
    },
    remove: (id) => {
      R.people.value = R.people.peek().filter((p) => p.id !== id);
      R.items.value = R.items
        .peek()
        .map((i) =>
          i.assignedTo.includes(id)
            ? { ...i, assignedTo: i.assignedTo.filter((x) => x !== id) }
            : i,
        );
    },
    share: () => {
      clipboard.write(shareLink());
      toast("Ссылка скопирована");
    },
    copyCode: () => {
      clipboard.write(R.roomCode.peek());
      toast("Код скопирован");
    },
    next: () => {
      if (R.people.peek().length < 2) {
        error.value = "Добавьте хотя бы одного участника";
        return;
      }
      Router.push(assignScreen());
    },
  });
};

// ───────── раздача блюд
const assignScreen = () => {
  const error = signal<string | null>(null);
  const data = computed(() => ({
    items: R.items.value,
    people: R.people.value,
    unassigned: calc(R.items.value, R.people.value, 0, 0, "exact").unassigned,
    error: error.value,
  }));
  return AssignView(data, {
    back: () => Router.pop(),
    toggle: (itemId, personId) => {
      R.items.value = R.items.peek().map((i) =>
        i.id !== itemId
          ? i
          : {
              ...i,
              assignedTo: i.assignedTo.includes(personId)
                ? i.assignedTo.filter((x) => x !== personId)
                : [...i.assignedTo, personId],
            },
      );
      error.value = null;
    },
    splitAll: (itemId) => {
      const all = R.people.peek().map((p) => p.id);
      R.items.value = R.items
        .peek()
        .map((i) => (i.id === itemId ? { ...i, assignedTo: all } : i));
      error.value = null;
    },
    next: () => {
      const n = calc(R.items.peek(), R.people.peek(), 0, 0, "exact").unassigned;
      if (n > 0) {
        error.value = `Осталось раздать позиций: ${n}`;
        return;
      }
      Router.push(summaryScreen());
    },
  });
};

// ───────── итог
const summaryScreen = () => {
  const c = computed(() =>
    calc(
      R.items.value,
      R.people.value,
      R.tipPercent.value,
      R.discount.value,
      R.roundMode.value,
    ),
  );
  const data = computed(() => ({
    shares: R.people.value.map((p) => ({
      person: p,
      amount: c.value.amounts[p.id] ?? 0,
      itemsCount: c.value.counts[p.id] ?? 0,
    })),
    subtotal: c.value.subtotal,
    tip: c.value.tip,
    discount: c.value.discount,
    rounding: c.value.rounding,
    roundMode: R.roundMode.value,
    total: c.value.total,
  }));
  const busy = signal(false);
  return SummaryView(data, {
    back: () => Router.pop(),
    setRoundMode: (m) => {
      R.roundMode.value = m;
    },
    shareResult: () => {
      const lines = R.people
        .peek()
        .map((p) => `${p.name} — ${rub(c.peek().amounts[p.id] ?? 0)}`);
      clipboard.write(
        `${R.merchant.peek()}: всего ${rub(c.peek().total)}\n${lines.join("\n")}\n${shareLink()}`,
      );
      toast("Расчёт скопирован");
    },
    pay: async () => {
      if (busy.peek()) return;
      busy.value = true;
      try {
        await api.saveBill(R.toStored("active"));
        Router.push(paymentScreen());
      } catch (e) {
        toast(msgOf(e, "Не удалось сохранить счёт"));
      } finally {
        busy.value = false;
      }
    },
  });
};

// ───────── оплата
const paymentScreen = () => {
  const code = R.roomCode.peek();
  const roster = R.people.peek();
  const org = roster[0];
  const others = roster.slice(1);
  const mine = profileName.peek().trim().toLowerCase();
  const payer =
    others.find((p) => p.name.trim().toLowerCase() === mine) ??
    others.find((p) => !R.paidIds.peek().includes(p.id)) ??
    others[0] ??
    org;

  const qrImage = signal<string | null>(null);
  const sending = signal(false);
  const refused = signal<Failure | null>(null);
  const amounts = () =>
    calc(
      R.items.value,
      R.people.value,
      R.tipPercent.value,
      R.discount.value,
      R.roundMode.value,
    ).amounts;
  const payload = () => {
    const sbp = R.payeeSbp.value;
    const sum = amounts()[payer.id] ?? 0;
    return isSbpLink(sbp)
      ? `${sbp}${sbp.includes("?") ? "&" : "?"}sum=${sum}`
      : `tel:${sbp}?sum=${sum}`;
  };
  const data = computed<PaymentData>(() => {
    const a = amounts();
    const paid = R.paidIds.value;
    return {
      payee: org.name,
      myAmount: a[payer.id] ?? 0,
      qrPayload: payload(),
      qrImage: qrImage.value,
      members: others.map((p) => ({
        person: p,
        amount: a[p.id] ?? 0,
        paid: paid.includes(p.id),
      })),
      iPaid: paid.includes(payer.id),
      sending: sending.value,
      refused: refused.value,
    };
  });
  const loadQr = async () => {
    if (mock.peek()) return;
    try {
      qrImage.value = await api.qr(code, payer.id);
    } catch (e) {
      refused.value = {
        message: msgOf(e, "Не удалось получить QR-код"),
        offline: false,
      };
    }
  };
  const screen = PaymentView(data, {
    back: () => Router.pop(),
    iPaid: async () => {
      if (sending.peek()) return;
      sending.value = true;
      refused.value = null;
      try {
        R.paidIds.value = await api.pay(code, payer.id);
      } catch (e) {
        const message = msgOf(e, "Не удалось отметить оплату");
        refused.value = { message, offline: message.startsWith("Нет связи") };
      } finally {
        sending.value = false;
      }
    },
    remind: (id) => {
      const p = others.find((x) => x.id === id);
      if (!p) return;
      clipboard.write(
        `${p.name}, не забудьте перевести ${rub(amounts()[id] ?? 0)} для «${R.merchant.peek()}». ${shareLink()}`,
      );
      toast("Напоминание скопировано");
    },
    copyLink: () => {
      clipboard.write(payload());
      toast("Ссылка скопирована");
    },
    finish: async () => {
      await api.closeBill(code);
      billsRes.reload();
      Router.pop(0);
    },
  });
  void loadQr();
  return screen;
};

export const mainTabs = () =>
  UITabs({
    home: { ...tabs.home, screen: homeScreen() },
    history: { ...tabs.history, screen: historyScreen() },
    settings: { ...tabs.settings, screen: settingsScreen() },
  });
