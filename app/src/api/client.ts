import AsyncStorage from "@react-native-async-storage/async-storage";

import { normalizeRoomCode } from "../utils/format";
import {
  calculateRoomSplit,
  fromKopecks,
  toKopecks,
} from "../utils/split";

const ROOMS_STORAGE_KEY = "fairsplit.rooms.v1";
export const DEMO_ROOM_ID = "K7M2QP";
export const DEMO_OWNER_TOKEN = "demo-owner-token";
export const DEMO_OWNER_PARTICIPANT_ID = "p-anna";

export interface PaymentDetailsPayload {
  recipient_name: string;
  personal_acc: string;
  bank_name: string;
  bic: string;
  corresp_acc: string;
  purpose?: string | null;
}

export interface ReceiptItemDto {
  id: string;
  name: string;
  price: number;
  quantity: number;
  claimed_by: string[];
}

export interface ParticipantDto {
  id: string;
  name: string;
  total_owed: number;
  is_paid: boolean;
}

export interface RoomStateDto {
  room_id: string;
  owner_name: string;
  payment_details: PaymentDetailsPayload | null;
  items: ReceiptItemDto[];
  participants: ParticipantDto[];
  total_amount: number;
  payment_url: string | null;
  round_to_ruble?: boolean;
  rounding_delta?: number;
}

export interface CreateRoomResponse {
  room_id: string;
  owner_participant_id: string;
  owner_token: string;
  share_url: string;
}

export interface GuestAuthResponse {
  participant_id: string;
  name: string;
}

export interface PaymentQRDto {
  total_owed: number;
  gost_payload: string;
  qr_code_base64: string;
  payment_url: string | null;
}

/** Файл фото чека (локальный визуальный шаг без отправки на сервер). */
export interface ReceiptFile {
  uri: string;
  name: string;
  type: string;
}

export interface ApiErrorPayload {
  code?: string;
  message?: string;
  retryable?: boolean;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly retryable?: boolean;

  constructor(message: string, status: number, payload?: ApiErrorPayload) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = payload?.code;
    this.retryable = payload?.retryable;
  }
}

interface StoredRoomRecord {
  owner_token: string;
  owner_participant_id: string;
  share_url: string;
  state: RoomStateDto;
}

function generateRoomCode(): string {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  let code = "";
  for (let i = 0; i < 6; i++) {
    code += alphabet[Math.floor(Math.random() * alphabet.length)];
  }
  return code;
}

function generateId(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random()
    .toString(36)
    .slice(2, 7)}`;
}

export function buildDemoReceiptItems(): ReceiptItemDto[] {
  return [
    {
      id: generateId("item"),
      name: "Пицца Маргарита",
      price: 690,
      quantity: 1,
      claimed_by: [],
    },
    {
      id: generateId("item"),
      name: "Паста Карбонара",
      price: 540,
      quantity: 1,
      claimed_by: [],
    },
    {
      id: generateId("item"),
      name: "Лимонад Манго-Маракуйя",
      price: 320,
      quantity: 2,
      claimed_by: [],
    },
    {
      id: generateId("item"),
      name: "Чизкейк Нью-Йорк",
      price: 340,
      quantity: 1,
      claimed_by: [],
    },
  ];
}

function recalculateRoomState(state: RoomStateDto): RoomStateDto {
  const roundToRuble = Boolean(state.round_to_ruble);
  const split = calculateRoomSplit(
    state.items,
    state.participants,
    roundToRuble
  );

  const participants = state.participants.map((p) => ({
    ...p,
    total_owed: fromKopecks(split.amountsKopecks[p.id] ?? 0),
  }));

  return {
    ...state,
    participants,
    total_amount: fromKopecks(split.totalKopecks),
    round_to_ruble: roundToRuble,
    rounding_delta: fromKopecks(split.roundingDeltaKopecks),
  };
}

function buildDemoRoomRecord(): StoredRoomRecord {
  const initialState: RoomStateDto = {
    room_id: DEMO_ROOM_ID,
    owner_name: "Анна",
    payment_details: {
      recipient_name: "Анна С.",
      personal_acc: "40817810099910004312",
      bank_name: "ПАО Сбербанк",
      bic: "044525225",
      corresp_acc: "30101810400000000225",
      purpose: "Возврат долга по чеку K7M2QP (FairSplit)",
    },
    items: [
      {
        id: "demo-1",
        name: "Пицца Маргарита",
        price: 690,
        quantity: 1,
        claimed_by: ["p-anna", "p-boris"],
      },
      {
        id: "demo-2",
        name: "Паста Карбонара",
        price: 540,
        quantity: 1,
        claimed_by: ["p-boris"],
      },
      {
        id: "demo-3",
        name: "Лимонад Манго-Маракуйя",
        price: 320,
        quantity: 2,
        claimed_by: ["p-anna", "p-viktor"],
      },
      {
        id: "demo-4",
        name: "Чизкейк Нью-Йорк",
        price: 340,
        quantity: 1,
        claimed_by: ["p-viktor"],
      },
    ],
    participants: [
      { id: "p-anna", name: "Анна", total_owed: 0, is_paid: true },
      { id: "p-boris", name: "Борис", total_owed: 0, is_paid: true },
      { id: "p-viktor", name: "Виктор", total_owed: 0, is_paid: false },
    ],
    total_amount: 0,
    payment_url: null,
    round_to_ruble: false,
  };

  return {
    owner_token: DEMO_OWNER_TOKEN,
    owner_participant_id: DEMO_OWNER_PARTICIPANT_ID,
    share_url: `https://fairsplit.app/r/${DEMO_ROOM_ID}`,
    state: recalculateRoomState(initialState),
  };
}

async function readRoomsMap(): Promise<Record<string, StoredRoomRecord>> {
  let rooms: Record<string, StoredRoomRecord> = {};
  try {
    const raw = await AsyncStorage.getItem(ROOMS_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Record<string, StoredRoomRecord>;
      if (parsed && typeof parsed === "object") {
        rooms = parsed;
      }
    }
  } catch {
    rooms = {};
  }

  if (!rooms[DEMO_ROOM_ID]) {
    rooms[DEMO_ROOM_ID] = buildDemoRoomRecord();
    await AsyncStorage.setItem(ROOMS_STORAGE_KEY, JSON.stringify(rooms));
  }
  return rooms;
}

async function writeRoomsMap(
  rooms: Record<string, StoredRoomRecord>
): Promise<void> {
  await AsyncStorage.setItem(ROOMS_STORAGE_KEY, JSON.stringify(rooms));
}

async function requireRoomRecord(roomId: string): Promise<{
  rooms: Record<string, StoredRoomRecord>;
  record: StoredRoomRecord;
  normalizedId: string;
}> {
  const normalizedId = normalizeRoomCode(roomId);
  const rooms = await readRoomsMap();
  const record = rooms[normalizedId];
  if (!record) {
    throw new ApiError(`Комната ${normalizedId} не найдена`, 404, {
      code: "ROOM_NOT_FOUND",
    });
  }
  return { rooms, record, normalizedId };
}

function buildGostPayload(
  details: PaymentDetailsPayload | null,
  amountRub: number,
  roomId: string
): string {
  if (!details) {
    return "";
  }
  const sumKopecks = toKopecks(amountRub);
  const parts = [
    "ST00012",
    `Name=${details.recipient_name}`,
    `PersonalAcc=${details.personal_acc}`,
    `BankName=${details.bank_name}`,
    `BIC=${details.bic}`,
    `CorrespAcc=${details.corresp_acc}`,
    `Sum=${sumKopecks}`,
    `Purpose=${details.purpose || `Возврат долга по чеку ${roomId} (FairSplit)`}`,
  ];
  return parts.join("|");
}

export const splitBillApi = {
  getDemoSession: () => ({
    roomId: DEMO_ROOM_ID,
    ownerParticipantId: DEMO_OWNER_PARTICIPANT_ID,
    ownerToken: DEMO_OWNER_TOKEN,
    shareUrl: `https://fairsplit.app/r/${DEMO_ROOM_ID}`,
  }),

  createRoom: async (
    ownerName: string,
    paymentDetails?: PaymentDetailsPayload | null,
    paymentUrl?: string | null
  ): Promise<CreateRoomResponse> => {
    const rooms = await readRoomsMap();
    let roomId = generateRoomCode();
    while (rooms[roomId]) {
      roomId = generateRoomCode();
    }
    const ownerParticipantId = generateId("p");
    const ownerToken = generateId("tok");
    const shareUrl = `https://fairsplit.app/r/${roomId}`;
    const trimmedOwner = ownerName.trim() || "Организатор";

    const state = recalculateRoomState({
      room_id: roomId,
      owner_name: trimmedOwner,
      payment_details: paymentDetails ?? null,
      items: [],
      participants: [
        {
          id: ownerParticipantId,
          name: trimmedOwner,
          total_owed: 0,
          is_paid: true,
        },
      ],
      total_amount: 0,
      payment_url: paymentUrl?.trim() || null,
      round_to_ruble: false,
    });

    rooms[roomId] = {
      owner_token: ownerToken,
      owner_participant_id: ownerParticipantId,
      share_url: shareUrl,
      state,
    };
    await writeRoomsMap(rooms);

    return {
      room_id: roomId,
      owner_participant_id: ownerParticipantId,
      owner_token: ownerToken,
      share_url: shareUrl,
    };
  },

  updatePayment: async (
    roomId: string,
    _ownerToken: string,
    paymentDetails: PaymentDetailsPayload | null,
    paymentUrl?: string | null
  ): Promise<RoomStateDto> => {
    const { rooms, record } = await requireRoomRecord(roomId);
    record.state = recalculateRoomState({
      ...record.state,
      payment_details: paymentDetails,
      payment_url: paymentUrl?.trim() || null,
    });
    await writeRoomsMap(rooms);
    return record.state;
  },

  getRoom: async (roomId: string): Promise<RoomStateDto> => {
    const { record } = await requireRoomRecord(roomId);
    record.state = recalculateRoomState(record.state);
    return record.state;
  },

  loadDemoReceipt: async (roomId: string): Promise<RoomStateDto> => {
    const { rooms, record } = await requireRoomRecord(roomId);
    const demoItems = buildDemoReceiptItems();
    record.state = recalculateRoomState({
      ...record.state,
      items: demoItems,
    });
    await writeRoomsMap(rooms);
    return record.state;
  },

  uploadReceipt: async (
    roomId: string,
    _ownerToken: string,
    _file?: ReceiptFile
  ): Promise<RoomStateDto> => {
    return splitBillApi.loadDemoReceipt(roomId);
  },

  updateItems: async (
    roomId: string,
    _ownerToken: string,
    items: ReceiptItemDto[]
  ): Promise<RoomStateDto> => {
    const { rooms, record } = await requireRoomRecord(roomId);
    const validIds = new Set(record.state.participants.map((p) => p.id));
    const sanitized = items.map((item) => ({
      ...item,
      claimed_by: item.claimed_by.filter((id) => validIds.has(id)),
    }));
    record.state = recalculateRoomState({
      ...record.state,
      items: sanitized,
    });
    await writeRoomsMap(rooms);
    return record.state;
  },

  setRoundToRuble: async (
    roomId: string,
    roundToRuble: boolean
  ): Promise<RoomStateDto> => {
    const { rooms, record } = await requireRoomRecord(roomId);
    record.state = recalculateRoomState({
      ...record.state,
      round_to_ruble: roundToRuble,
    });
    await writeRoomsMap(rooms);
    return record.state;
  },

  claimItem: async (
    roomId: string,
    itemId: string,
    participantId: string,
    participantName?: string
  ): Promise<RoomStateDto> => {
    const { rooms, record } = await requireRoomRecord(roomId);
    const exists = record.state.participants.some((p) => p.id === participantId);
    if (!exists && participantName?.trim()) {
      record.state.participants = [
        ...record.state.participants,
        {
          id: participantId,
          name: participantName.trim(),
          total_owed: 0,
          is_paid: false,
        },
      ];
    }

    record.state.items = record.state.items.map((item) => {
      if (item.id !== itemId) {
        return item;
      }
      const hasClaim = item.claimed_by.includes(participantId);
      return {
        ...item,
        claimed_by: hasClaim
          ? item.claimed_by.filter((id) => id !== participantId)
          : [...item.claimed_by, participantId],
      };
    });

    record.state = recalculateRoomState(record.state);
    await writeRoomsMap(rooms);
    return record.state;
  },

  createGuest: async (
    roomId: string,
    name: string
  ): Promise<GuestAuthResponse> => {
    const trimmed = name.trim();
    if (!trimmed) {
      throw new ApiError("Введите имя участника", 400);
    }
    const { rooms, record } = await requireRoomRecord(roomId);
    const existing = record.state.participants.find(
      (p) => p.name.toLowerCase() === trimmed.toLowerCase()
    );
    if (existing) {
      return { participant_id: existing.id, name: existing.name };
    }
    const participantId = generateId("p");
    record.state = recalculateRoomState({
      ...record.state,
      participants: [
        ...record.state.participants,
        {
          id: participantId,
          name: trimmed,
          total_owed: 0,
          is_paid: false,
        },
      ],
    });
    await writeRoomsMap(rooms);
    return { participant_id: participantId, name: trimmed };
  },

  setParticipantPaid: async (
    roomId: string,
    participantId: string,
    isPaid: boolean
  ): Promise<RoomStateDto> => {
    const { rooms, record } = await requireRoomRecord(roomId);
    record.state = recalculateRoomState({
      ...record.state,
      participants: record.state.participants.map((p) =>
        p.id === participantId ? { ...p, is_paid: isPaid } : p
      ),
    });
    await writeRoomsMap(rooms);
    return record.state;
  },

  getPaymentData: async (
    roomId: string,
    participantId: string
  ): Promise<PaymentQRDto> => {
    const { record, normalizedId } = await requireRoomRecord(roomId);
    const recalculated = recalculateRoomState(record.state);
    const participant = recalculated.participants.find(
      (p) => p.id === participantId
    );
    if (!participant) {
      throw new ApiError("Участник не найден", 404);
    }
    return {
      total_owed: participant.total_owed,
      gost_payload: buildGostPayload(
        recalculated.payment_details,
        participant.total_owed,
        normalizedId
      ),
      qr_code_base64: "",
      payment_url: recalculated.payment_url,
    };
  },
};
