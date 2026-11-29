export const API_V1_BASE_URL =
  process.env.EXPO_PUBLIC_API_URL || "http://localhost:8000/api/v1";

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

/** Файл фото чека в формате, ожидаемом FormData React Native. */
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

function parseApiError(text: string, status: number): ApiError {
  try {
    const parsed = JSON.parse(text) as { detail?: unknown };
    const detail = parsed.detail;

    if (detail && typeof detail === "object" && !Array.isArray(detail)) {
      const payload = detail as ApiErrorPayload;
      return new ApiError(
        payload.message || "Ошибка запроса к серверу",
        status,
        payload
      );
    }
    if (typeof detail === "string" && detail) {
      return new ApiError(detail, status);
    }
    if (Array.isArray(detail)) {
      const message = detail
        .map((entry) => {
          if (entry && typeof entry === "object" && "msg" in entry) {
            return String((entry as { msg: unknown }).msg);
          }
          return String(entry);
        })
        .join("; ");
      return new ApiError(message || "Ошибка валидации запроса", status);
    }
  } catch {
    // Ответ не JSON — покажем его как есть.
  }
  return new ApiError(
    `API ${status}: ${text.slice(0, 200) || "пустой ответ"}`,
    status
  );
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_V1_BASE_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
  });

  if (!response.ok) {
    throw parseApiError(await response.text(), response.status);
  }
  return (await response.json()) as T;
}

export const splitBillApi = {
  health: () => request<{ status: string; service: string }>("/health"),

  createRoom: (
    ownerName: string,
    paymentDetails?: PaymentDetailsPayload | null,
    paymentUrl?: string | null
  ) =>
    request<CreateRoomResponse>("/rooms", {
      method: "POST",
      body: JSON.stringify({
        owner_name: ownerName,
        payment_details: paymentDetails ?? null,
        payment_url: paymentUrl?.trim() || null,
      }),
    }),

  updatePayment: (
    roomId: string,
    ownerToken: string,
    paymentDetails: PaymentDetailsPayload | null,
    paymentUrl?: string | null
  ) =>
    request<RoomStateDto>(`/rooms/${encodeURIComponent(roomId)}/payment`, {
      method: "PUT",
      headers: {
        "X-Owner-Token": ownerToken,
      },
      body: JSON.stringify({
        payment_details: paymentDetails,
        payment_url: paymentUrl?.trim() || null,
      }),
    }),

  getRoom: (roomId: string) =>
    request<RoomStateDto>(`/rooms/${encodeURIComponent(roomId)}`),

  uploadReceipt: async (
    roomId: string,
    ownerToken: string,
    file: ReceiptFile
  ) => {
    const formData = new FormData();
    formData.append("file", file as unknown as Blob);

    const response = await fetch(
      `${API_V1_BASE_URL}/rooms/${encodeURIComponent(roomId)}/receipt`,
      {
        method: "POST",
        headers: {
          "X-Owner-Token": ownerToken,
        },
        body: formData,
      }
    );
    if (!response.ok) {
      throw parseApiError(await response.text(), response.status);
    }
    return (await response.json()) as RoomStateDto;
  },

  updateItems: (
    roomId: string,
    ownerToken: string,
    items: ReceiptItemDto[]
  ) =>
    request<RoomStateDto>(`/rooms/${encodeURIComponent(roomId)}/items`, {
      method: "PUT",
      headers: {
        "X-Owner-Token": ownerToken,
      },
      body: JSON.stringify({
        items,
      }),
    }),

  claimItem: (
    roomId: string,
    itemId: string,
    participantId: string,
    participantName?: string
  ) =>
    request<RoomStateDto>(`/rooms/${encodeURIComponent(roomId)}/claim`, {
      method: "POST",
      body: JSON.stringify({
        item_id: itemId,
        participant_id: participantId,
        participant_name: participantName,
      }),
    }),

  createGuest: (roomId: string, name: string) =>
    request<GuestAuthResponse>("/auth/guest", {
      method: "POST",
      body: JSON.stringify({ room_id: roomId, name }),
    }),

  getPaymentData: (roomId: string, participantId: string) =>
    request<PaymentQRDto>(
      `/rooms/${encodeURIComponent(roomId)}/pay/${encodeURIComponent(participantId)}`
    ),
};
