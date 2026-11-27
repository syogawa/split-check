export const API_V1_BASE_URL =
  process.env.EXPO_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export interface PaymentDetailsPayload {
  recipient_name: string;
  personal_acc: string;
  bank_name: string;
  bic: string;
  corresp_acc: string;
  purpose?: string;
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
  payment_details: PaymentDetailsPayload;
  items: ReceiptItemDto[];
  participants: ParticipantDto[];
  total_amount: number;
}

export interface PaymentQRDto {
  room_id: string;
  participant_id: string;
  participant_name: string;
  amount: number;
  gost_payload: string;
  qr_code_base64: string;
  is_paid: boolean;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_V1_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
    ...options,
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`API ${response.status}: ${text}`);
  }
  return (await response.json()) as T;
}

export const splitBillApi = {
  health: () => request<{ status: string; service: string }>("/health"),

  createRoom: (ownerName: string, paymentDetails: PaymentDetailsPayload) =>
    request<RoomStateDto>("/rooms", {
      method: "POST",
      body: JSON.stringify({
        owner_name: ownerName,
        payment_details: paymentDetails,
      }),
    }),

  getRoom: (roomId: string) =>
    request<RoomStateDto>(`/rooms/${encodeURIComponent(roomId)}`),

  uploadReceipt: async (roomId: string, file: Blob | File) => {
    const formData = new FormData();
    formData.append("file", file);
    const response = await fetch(
      `${API_V1_BASE_URL}/rooms/${encodeURIComponent(roomId)}/receipt`,
      { method: "POST", body: formData }
    );
    if (!response.ok) {
      throw new Error(`Upload failed: ${response.status}`);
    }
    return (await response.json()) as RoomStateDto;
  },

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

  getPaymentQr: (roomId: string, participantId: string) =>
    request<PaymentQRDto>(
      `/rooms/${encodeURIComponent(roomId)}/pay/${encodeURIComponent(participantId)}`
    ),

  confirmPayment: (roomId: string, participantId: string) =>
    request<{ room_id: string; participant_id: string; is_paid: boolean; message: string }>(
      `/rooms/${encodeURIComponent(roomId)}/pay/${encodeURIComponent(participantId)}/confirm`,
      { method: "POST" }
    ),
};
