import AsyncStorage from "@react-native-async-storage/async-storage";
import { useCallback, useEffect, useState } from "react";

import { PaymentDetailsPayload, RoomStateDto, splitBillApi } from "../api/client";

const SESSION_KEY = "fairsplit.organizer.session";
const PAYMENT_SETTINGS_KEY = "fairsplit.organizer.payment_settings";

export type PaymentMode = "link" | "gost";

export interface SavedPaymentSettings {
  mode: PaymentMode;
  paymentUrl: string;
  paymentDetails: PaymentDetailsPayload | null;
}

export interface OrganizerSession {
  roomId: string;
  ownerParticipantId: string;
  ownerToken: string;
  shareUrl: string;
}

export interface RoomStoreState {
  room: RoomStateDto | null;
  loading: boolean;
  error: string | null;
}

export const initialRoomStoreState: RoomStoreState = {
  room: null,
  loading: false,
  error: null,
};

export function toMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export async function loadSession(): Promise<OrganizerSession | null> {
  try {
    const raw = await AsyncStorage.getItem(SESSION_KEY);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as OrganizerSession;
    if (
      !parsed.roomId ||
      !parsed.ownerParticipantId ||
      !parsed.ownerToken ||
      !parsed.shareUrl
    ) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export async function saveSession(session: OrganizerSession): Promise<void> {
  await AsyncStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

export async function clearSession(): Promise<void> {
  await AsyncStorage.removeItem(SESSION_KEY);
}

export async function loadPaymentSettings(): Promise<SavedPaymentSettings | null> {
  try {
    const raw = await AsyncStorage.getItem(PAYMENT_SETTINGS_KEY);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as Partial<SavedPaymentSettings>;
    return {
      mode: parsed.mode === "gost" ? "gost" : "link",
      paymentUrl: typeof parsed.paymentUrl === "string" ? parsed.paymentUrl : "",
      paymentDetails: parsed.paymentDetails ?? null,
    };
  } catch {
    return null;
  }
}

export async function savePaymentSettings(
  settings: SavedPaymentSettings
): Promise<void> {
  await AsyncStorage.setItem(PAYMENT_SETTINGS_KEY, JSON.stringify(settings));
}

/** Загружает комнату и позволяет обновить её после изменений. */
export function useOrganizerRoom(roomId: string) {
  const [room, setRoom] = useState<RoomStateDto | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async (): Promise<RoomStateDto | null> => {
    setLoading(true);
    setError(null);
    try {
      const next = await splitBillApi.getRoom(roomId);
      setRoom(next);
      return next;
    } catch (loadError) {
      setError(toMessage(loadError));
      return null;
    } finally {
      setLoading(false);
    }
  }, [roomId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { room, setRoom, loading, error, refresh };
}
