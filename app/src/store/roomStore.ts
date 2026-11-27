import { RoomStateDto, splitBillApi } from "../api/client";
import { normalizeRoomCode } from "../utils/format";

export interface RoomStoreState {
  room: RoomStateDto | null;
  participantId: string;
  participantName: string;
  loading: boolean;
  error: string | null;
}

export const initialRoomStoreState: RoomStoreState = {
  room: null,
  participantId: "",
  participantName: "",
  loading: false,
  error: null,
};

export async function loadRoom(roomCode: string): Promise<RoomStateDto> {
  return splitBillApi.getRoom(normalizeRoomCode(roomCode));
}

export async function toggleItemClaim(
  roomCode: string,
  itemId: string,
  participantId: string,
  participantName?: string
): Promise<RoomStateDto> {
  return splitBillApi.claimItem(
    normalizeRoomCode(roomCode),
    itemId,
    participantId,
    participantName
  );
}
