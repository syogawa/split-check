import { NativeStackScreenProps } from "@react-navigation/native-stack";
import * as Clipboard from "expo-clipboard";
import React, { useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

import { PaymentQRDto, splitBillApi } from "../api/client";
import { QrCodeModal } from "../components/QrCodeModal";
import { RootStackParamList } from "../navigation/types";
import { toMessage, useOrganizerRoom } from "../store/roomStore";
import { COLORS, SPACING } from "../theme/colors";
import { formatRub } from "../utils/format";

type Props = NativeStackScreenProps<RootStackParamList, "Payment">;

export function PaymentScreen({ route }: Props) {
  const { roomId, shareUrl, ownerParticipantId } = route.params;
  const { room, loading, error, refresh } = useOrganizerRoom(roomId);
  const [guestName, setGuestName] = useState("");
  const [creatingGuest, setCreatingGuest] = useState(false);
  const [assigningId, setAssigningId] = useState<string | null>(null);
  const [qrLoadingId, setQrLoadingId] = useState<string | null>(null);
  const [qr, setQr] = useState<PaymentQRDto | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  async function createGuest() {
    setActionError(null);
    if (!guestName.trim()) {
      setActionError("Введите имя гостя");
      return;
    }
    setCreatingGuest(true);
    try {
      await splitBillApi.createGuest(roomId, guestName.trim());
      setGuestName("");
      await refresh();
    } catch (createError) {
      setActionError(toMessage(createError));
    } finally {
      setCreatingGuest(false);
    }
  }

  async function assignAllItems(participantId: string) {
    setActionError(null);
    if (!room || room.items.length === 0) {
      setActionError("Сначала добавьте позиции чека");
      return;
    }
    setAssigningId(participantId);
    try {
      const unclaimedItems = room.items.filter(
        (item) => !item.claimed_by.includes(participantId)
      );
      await Promise.all(
        unclaimedItems.map((item) =>
          splitBillApi.claimItem(roomId, item.id, participantId)
        )
      );
      await refresh();
    } catch (assignError) {
      setActionError(toMessage(assignError));
    } finally {
      setAssigningId(null);
    }
  }

  async function showQr(participantId: string) {
    setActionError(null);
    setQrLoadingId(participantId);
    try {
      setQr(await splitBillApi.getPaymentData(roomId, participantId));
    } catch (qrError) {
      setQr(null);
      setActionError(toMessage(qrError));
    } finally {
      setQrLoadingId(null);
    }
  }

  async function copyShareUrl() {
    await Clipboard.setStringAsync(shareUrl);
    setCopied(true);
  }

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Оплата и ссылка для гостей</Text>

      <Text style={styles.sectionTitle}>Ссылка на комнату</Text>
      <TextInput
        editable={false}
        multiline
        style={styles.shareInput}
        value={shareUrl}
      />
      <View style={styles.row}>
        <TouchableOpacity onPress={() => void copyShareUrl()} style={styles.button}>
          <Text style={styles.buttonText}>Копировать</Text>
        </TouchableOpacity>
        <TouchableOpacity
          onPress={() => void Share.share({ message: shareUrl, url: shareUrl })}
          style={styles.button}
        >
          <Text style={styles.buttonText}>Отправить</Text>
        </TouchableOpacity>
      </View>
      {copied ? <Text style={styles.hint}>Ссылка скопирована</Text> : null}

      <Text style={styles.sectionTitle}>Реквизиты организатора</Text>
      {room ? (
        <View style={styles.card}>
          <Text style={styles.cardText}>
            {room.payment_details.recipient_name} · {room.payment_details.bank_name}
          </Text>
          <Text style={styles.cardText}>
            Счёт {room.payment_details.personal_acc} · БИК {room.payment_details.bic}
          </Text>
          <Text style={styles.cardText}>
            Ссылка на перевод: {room.payment_url ?? "не задана"}
          </Text>
        </View>
      ) : null}

      <Text style={styles.sectionTitle}>Гости и QR-коды</Text>
      <Text style={styles.hint}>
        Гости добавляются и выбирают позиции на странице по ссылке выше. Здесь
        можно создать гостя и назначить ему позиции для демонстрации QR.
      </Text>

      <View style={styles.row}>
        <TextInput
          onChangeText={setGuestName}
          placeholder="Имя гостя"
          placeholderTextColor={COLORS.textSecondary}
          style={[styles.input, styles.guestInput]}
          value={guestName}
        />
        <TouchableOpacity
          disabled={creatingGuest}
          onPress={() => void createGuest()}
          style={styles.button}
        >
          {creatingGuest ? (
            <ActivityIndicator color="#FFFFFF" />
          ) : (
            <Text style={styles.buttonText}>Добавить</Text>
          )}
        </TouchableOpacity>
      </View>

      {loading ? (
        <ActivityIndicator color={COLORS.primary} />
      ) : error ? (
        <View>
          <Text style={styles.error}>Не удалось загрузить комнату: {error}</Text>
          <TouchableOpacity onPress={() => void refresh()}>
            <Text style={styles.link}>Повторить</Text>
          </TouchableOpacity>
        </View>
      ) : (room?.participants.length ?? 0) === 0 ? (
        <View style={styles.empty}>
          <Text style={styles.emptyText}>В комнате пока нет участников.</Text>
        </View>
      ) : (
        (room?.participants ?? []).map((participant) => (
          <View key={participant.id} style={styles.participant}>
            <Text style={styles.participantName}>
              {participant.name}
              {participant.id === ownerParticipantId ? " (организатор)" : ""}
            </Text>
            <Text style={styles.participantAmount}>
              Долг: {formatRub(participant.total_owed)}
            </Text>
            <View style={styles.row}>
              <TouchableOpacity
                disabled={qrLoadingId === participant.id}
                onPress={() => void showQr(participant.id)}
                style={styles.smallButton}
              >
                {qrLoadingId === participant.id ? (
                  <ActivityIndicator color="#FFFFFF" />
                ) : (
                  <Text style={styles.buttonText}>Показать QR</Text>
                )}
              </TouchableOpacity>
              <TouchableOpacity
                disabled={assigningId === participant.id}
                onPress={() => void assignAllItems(participant.id)}
                style={styles.smallSecondaryButton}
              >
                <Text style={styles.link}>
                  {assigningId === participant.id
                    ? "Назначаем…"
                    : "Назначить все позиции"}
                </Text>
              </TouchableOpacity>
            </View>
          </View>
        ))
      )}

      {actionError ? <Text style={styles.error}>{actionError}</Text> : null}

      {qr ? <QrCodeModal onClose={() => setQr(null)} payment={qr} /> : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    backgroundColor: COLORS.background,
    flexGrow: 1,
    padding: SPACING.lg,
  },
  title: {
    color: COLORS.textPrimary,
    fontSize: 22,
    fontWeight: "700",
  },
  sectionTitle: {
    color: COLORS.textPrimary,
    fontSize: 16,
    fontWeight: "700",
    marginTop: SPACING.lg,
  },
  shareInput: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 8,
    borderWidth: 1,
    color: COLORS.textPrimary,
    fontSize: 13,
    marginTop: SPACING.sm,
    minHeight: 44,
    padding: SPACING.sm,
  },
  row: {
    flexDirection: "row",
    gap: SPACING.sm,
    marginTop: SPACING.sm,
  },
  button: {
    alignItems: "center",
    backgroundColor: COLORS.primary,
    borderRadius: 8,
    flex: 1,
    padding: SPACING.sm,
  },
  buttonText: {
    color: "#FFFFFF",
    fontWeight: "600",
  },
  hint: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginTop: SPACING.sm,
  },
  input: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 8,
    borderWidth: 1,
    color: COLORS.textPrimary,
    paddingHorizontal: SPACING.sm,
    paddingVertical: SPACING.sm,
  },
  guestInput: {
    flex: 2,
  },
  card: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 12,
    borderWidth: 1,
    marginTop: SPACING.sm,
    padding: SPACING.md,
  },
  cardText: {
    color: COLORS.textPrimary,
    fontSize: 13,
    marginBottom: SPACING.xs,
  },
  empty: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 12,
    borderWidth: 1,
    marginTop: SPACING.sm,
    padding: SPACING.md,
  },
  emptyText: {
    color: COLORS.textSecondary,
    textAlign: "center",
  },
  participant: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 12,
    borderWidth: 1,
    marginTop: SPACING.sm,
    padding: SPACING.md,
  },
  participantName: {
    color: COLORS.textPrimary,
    fontWeight: "600",
  },
  participantAmount: {
    color: COLORS.textSecondary,
    fontSize: 13,
    marginVertical: SPACING.xs,
  },
  smallButton: {
    alignItems: "center",
    backgroundColor: COLORS.primary,
    borderRadius: 8,
    flex: 1,
    padding: SPACING.sm,
  },
  smallSecondaryButton: {
    alignItems: "center",
    borderColor: COLORS.primary,
    borderRadius: 8,
    borderWidth: 1,
    flex: 1,
    padding: SPACING.sm,
  },
  link: {
    color: COLORS.primary,
    fontSize: 13,
    fontWeight: "600",
  },
  error: {
    color: COLORS.danger,
    fontSize: 13,
    marginTop: SPACING.md,
  },
});
