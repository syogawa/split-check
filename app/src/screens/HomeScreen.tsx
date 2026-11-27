import { PaymentDetailsPayload, splitBillApi } from "../api/client";
import { normalizeRoomCode } from "../utils/format";

export async function createNewRoom(ownerName: string, details: PaymentDetailsPayload) {
  return splitBillApi.createRoom(ownerName, details);
}

export async function joinExistingRoom(roomCode: string) {
  return splitBillApi.getRoom(normalizeRoomCode(roomCode));
}
