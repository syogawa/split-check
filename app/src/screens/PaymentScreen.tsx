import { NativeStackScreenProps } from "@react-navigation/native-stack";
import * as Clipboard from "expo-clipboard";
import React, { useEffect, useRef, useState } from "react";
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

import {
  PaymentDetailsPayload,
  PaymentQRDto,
  splitBillApi,
} from "../api/client";
import { QrCodeModal } from "../components/QrCodeModal";
import { RootStackParamList } from "../navigation/types";
import {
  loadPaymentSettings,
  PaymentMode,
  savePaymentSettings,
  toMessage,
  useOrganizerRoom,
} from "../store/roomStore";
import { COLORS, SPACING } from "../theme/colors";
import { formatRub } from "../utils/format";

const emptyDetails: PaymentDetailsPayload = {
  recipient_name: "",
  personal_acc: "",
  bank_name: "",
  bic: "",
  corresp_acc: "",
  purpose: "Возврат долга по чеку (FairSplit)",
};

function hasFilledGostDetails(details: PaymentDetailsPayload | null): boolean {
  if (!details) {
    return false;
  }
  return Boolean(
    details.recipient_name.trim() &&
      details.personal_acc.trim() &&
      details.bank_name.trim() &&
      details.bic.trim() &&
      details.corresp_acc.trim()
  );
}

type Props = NativeStackScreenProps<RootStackParamList, "Payment">;

export function PaymentScreen({ route, navigation }: Props) {
  const { roomId, shareUrl, ownerParticipantId, ownerToken } = route.params;
  const { room, setRoom, loading, error, refresh } = useOrganizerRoom(roomId);
  const [mode, setMode] = useState<PaymentMode>("link");
  const [paymentUrl, setPaymentUrl] = useState("");
  const [details, setDetails] = useState<PaymentDetailsPayload>(emptyDetails);
  const [savingPayment, setSavingPayment] = useState(false);
  const [paymentSavedMessage, setPaymentSavedMessage] = useState<string | null>(
    null
  );
  const [guestName, setGuestName] = useState("");
  const [creatingGuest, setCreatingGuest] = useState(false);
  const [assigningId, setAssigningId] = useState<string | null>(null);
  const [qrLoadingId, setQrLoadingId] = useState<string | null>(null);
  const [qr, setQr] = useState<PaymentQRDto | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const initializedRef = useRef(false);

  useEffect(() => {
    let active = true;
    void loadPaymentSettings().then((saved) => {
      if (!active || initializedRef.current) {
        return;
      }
      if (saved?.paymentUrl) {
        setPaymentUrl((current) => current || saved.paymentUrl);
      }
      if (saved?.paymentDetails) {
        setDetails((current) =>
          hasFilledGostDetails(current) ? current : saved.paymentDetails!
        );
      }
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!room || initializedRef.current) {
      return;
    }
    initializedRef.current = true;
    if (room.payment_url) {
      setPaymentUrl(room.payment_url);
    }
    if (room.payment_details) {
      setDetails({
        ...emptyDetails,
        ...room.payment_details,
      });
    }
  }, [room]);

  function updateDetail(key: keyof PaymentDetailsPayload, value: string) {
    setPaymentSavedMessage(null);
    setDetails((previous) => ({ ...previous, [key]: value }));
  }

  async function savePaymentConfig() {
    setActionError(null);
    setPaymentSavedMessage(null);

    const trimmedUrl = paymentUrl.trim();
    if (trimmedUrl && !/^https?:\/\//i.test(trimmedUrl)) {
      setActionError("Ссылка на перевод должна начинаться с http:// или https://");
      return;
    }

    let payloadDetails: PaymentDetailsPayload | null = null;
    if (mode === "link") {
      if (!trimmedUrl) {
        setActionError("Вставьте ссылку на перевод из вашего банка");
        return;
      }
    } else {
      if (!hasFilledGostDetails(details)) {
        setActionError("Заполните все обязательные поля ГОСТ-реквизитов");
        return;
      }
      payloadDetails = {
        recipient_name: details.recipient_name.trim(),
        personal_acc: details.personal_acc.trim(),
        bank_name: details.bank_name.trim(),
        bic: details.bic.trim(),
        corresp_acc: details.corresp_acc.trim(),
        purpose: details.purpose?.trim() || null,
      };
    }

    setSavingPayment(true);
    try {
      const updated = await splitBillApi.updatePayment(
        roomId,
        ownerToken,
        payloadDetails,
        trimmedUrl || null
      );
      setRoom(updated);
      await savePaymentSettings({
        mode,
        paymentUrl: trimmedUrl,
        paymentDetails:
          payloadDetails ??
          (hasFilledGostDetails(details) ? details : null),
      });
      setPaymentSavedMessage("Реквизиты сохранены");
    } catch (saveError) {
      setActionError(toMessage(saveError));
    } finally {
      setSavingPayment(false);
    }
  }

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

  async function togglePaid(participantId: string, currentPaid: boolean) {
    setActionError(null);
    try {
      const updated = await splitBillApi.setParticipantPaid(
        roomId,
        participantId,
        !currentPaid
      );
      setRoom(updated);
    } catch (paidError) {
      setActionError(toMessage(paidError));
    }
  }

  async function copyShareUrl() {
    await Clipboard.setStringAsync(shareUrl);
    setCopied(true);
  }

  return (
    <ScrollView
      contentContainerStyle={styles.container}
      keyboardShouldPersistTaps="handled"
    >
      <Text style={styles.title}>Итоги и оплата</Text>
      <Text style={styles.subtitle}>
        Комната {roomId}
        {room ? ` · Итого: ${formatRub(room.total_amount)}` : ""}
        {room?.round_to_ruble ? " · Округление до ₽ на организатора" : ""}
      </Text>

      <TouchableOpacity
        onPress={() => navigation.navigate("Items", route.params)}
        style={styles.itemsLinkButton}
      >
        <Text style={styles.itemsLinkButtonText}>
          ← Позиции и распределение ({room?.items.length ?? 0})
        </Text>
      </TouchableOpacity>

      <Text style={styles.sectionTitle}>Ссылка на комнату</Text>
      <TextInput
        editable={false}
        multiline
        style={styles.shareInput}
        value={shareUrl}
      />
      <View style={styles.row}>
        <TouchableOpacity
          onPress={() => void copyShareUrl()}
          style={styles.button}
        >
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

      <Text style={styles.sectionTitle}>Способ получения оплаты</Text>
      <View style={styles.tabs}>
        <TouchableOpacity
          onPress={() => {
            setMode("link");
            setPaymentSavedMessage(null);
          }}
          style={[styles.tab, mode === "link" && styles.tabActive]}
        >
          <Text
            style={[styles.tabText, mode === "link" && styles.tabTextActive]}
          >
            Быстрая ссылка
          </Text>
        </TouchableOpacity>
        <TouchableOpacity
          onPress={() => {
            setMode("gost");
            setPaymentSavedMessage(null);
          }}
          style={[styles.tab, mode === "gost" && styles.tabActive]}
        >
          <Text
            style={[styles.tabText, mode === "gost" && styles.tabTextActive]}
          >
            ГОСТ-QR (сумма подставится сама)
          </Text>
        </TouchableOpacity>
      </View>

      <View style={styles.card}>
        {mode === "link" ? (
          <View>
            <Text style={styles.label}>Ссылка на перевод из банка</Text>
            <TextInput
              autoCapitalize="none"
              keyboardType="url"
              onChangeText={(value) => {
                setPaymentUrl(value);
                setPaymentSavedMessage(null);
              }}
              placeholder="https://www.tinkoff.ru/rm/..."
              placeholderTextColor={COLORS.textSecondary}
              style={styles.input}
              value={paymentUrl}
            />
            <Text style={styles.hint}>
              Откройте свой банк → Переводы → Запросить деньги / Поделиться
              ссылкой и вставьте её сюда
            </Text>
          </View>
        ) : (
          <View>
            <Text style={styles.label}>ФИО получателя</Text>
            <TextInput
              onChangeText={(value) => updateDetail("recipient_name", value)}
              placeholder="Иван Иванович И."
              placeholderTextColor={COLORS.textSecondary}
              style={styles.input}
              value={details.recipient_name}
            />
            <Text style={styles.label}>Номер счёта</Text>
            <TextInput
              keyboardType="numeric"
              onChangeText={(value) => updateDetail("personal_acc", value)}
              placeholder="40817810099910004312"
              placeholderTextColor={COLORS.textSecondary}
              style={styles.input}
              value={details.personal_acc}
            />
            <Text style={styles.label}>БИК</Text>
            <TextInput
              keyboardType="numeric"
              onChangeText={(value) => updateDetail("bic", value)}
              placeholder="044525225"
              placeholderTextColor={COLORS.textSecondary}
              style={styles.input}
              value={details.bic}
            />
            <Text style={styles.label}>Банк</Text>
            <TextInput
              onChangeText={(value) => updateDetail("bank_name", value)}
              placeholder="ПАО Сбербанк"
              placeholderTextColor={COLORS.textSecondary}
              style={styles.input}
              value={details.bank_name}
            />
            <Text style={styles.label}>Корреспондентский счёт</Text>
            <TextInput
              keyboardType="numeric"
              onChangeText={(value) => updateDetail("corresp_acc", value)}
              placeholder="30101810400000000225"
              placeholderTextColor={COLORS.textSecondary}
              style={styles.input}
              value={details.corresp_acc}
            />
            <Text style={styles.label}>Назначение платежа (необязательно)</Text>
            <TextInput
              onChangeText={(value) => updateDetail("purpose", value)}
              placeholder="Возврат долга по чеку"
              placeholderTextColor={COLORS.textSecondary}
              style={styles.input}
              value={details.purpose ?? ""}
            />
          </View>
        )}

        <TouchableOpacity
          disabled={savingPayment}
          onPress={() => void savePaymentConfig()}
          style={[styles.saveButton, savingPayment && styles.disabledButton]}
        >
          {savingPayment ? (
            <ActivityIndicator color="#FFFFFF" />
          ) : (
            <Text style={styles.buttonText}>Сохранить реквизиты</Text>
          )}
        </TouchableOpacity>
        {paymentSavedMessage ? (
          <Text style={styles.successText}>{paymentSavedMessage}</Text>
        ) : null}
      </View>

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
            <View style={styles.participantHeader}>
              <Text style={styles.participantName}>
                {participant.name}
                {participant.id === ownerParticipantId ? " (организатор)" : ""}
              </Text>
              <Text
                style={[
                  styles.paidBadge,
                  participant.is_paid
                    ? styles.paidBadgeDone
                    : styles.paidBadgePending,
                ]}
              >
                {participant.is_paid ? "Оплачено ✓" : "Ожидает оплаты"}
              </Text>
            </View>
            <Text style={styles.participantAmount}>
              К оплате: {formatRub(participant.total_owed)}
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
                  <Text style={styles.buttonText}>QR / реквизиты</Text>
                )}
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => void togglePaid(participant.id, participant.is_paid)}
                style={[
                  styles.smallSecondaryButton,
                  participant.is_paid && styles.paidToggleActive,
                ]}
              >
                <Text style={styles.link}>
                  {participant.is_paid ? "Снять отметку" : "Отметить оплату"}
                </Text>
              </TouchableOpacity>
            </View>
            <TouchableOpacity
              disabled={assigningId === participant.id}
              onPress={() => void assignAllItems(participant.id)}
              style={styles.assignAllLink}
            >
              <Text style={styles.hint}>
                {assigningId === participant.id
                  ? "Назначаем…"
                  : "Назначить все позиции этому участнику"}
              </Text>
            </TouchableOpacity>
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
  subtitle: {
    color: COLORS.textSecondary,
    fontSize: 14,
    marginTop: 4,
  },
  itemsLinkButton: {
    alignItems: "center",
    backgroundColor: COLORS.primaryLight,
    borderRadius: 8,
    marginTop: SPACING.md,
    padding: SPACING.sm,
  },
  itemsLinkButtonText: {
    color: COLORS.primary,
    fontSize: 14,
    fontWeight: "600",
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
  tabs: {
    flexDirection: "row",
    gap: SPACING.sm,
    marginTop: SPACING.sm,
  },
  tab: {
    alignItems: "center",
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 8,
    borderWidth: 1,
    flex: 1,
    justifyContent: "center",
    paddingHorizontal: SPACING.sm,
    paddingVertical: SPACING.sm,
  },
  tabActive: {
    backgroundColor: COLORS.primaryLight,
    borderColor: COLORS.primary,
  },
  tabText: {
    color: COLORS.textSecondary,
    fontSize: 12,
    fontWeight: "600",
    textAlign: "center",
  },
  tabTextActive: {
    color: COLORS.primary,
  },
  label: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginBottom: SPACING.xs,
    marginTop: SPACING.sm,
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
  saveButton: {
    alignItems: "center",
    backgroundColor: COLORS.primary,
    borderRadius: 8,
    marginTop: SPACING.md,
    padding: SPACING.sm,
  },
  disabledButton: {
    opacity: 0.6,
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
  successText: {
    color: COLORS.primary,
    fontSize: 13,
    fontWeight: "600",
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
  participantHeader: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    gap: SPACING.xs,
  },
  participantName: {
    color: COLORS.textPrimary,
    fontWeight: "600",
  },
  paidBadge: {
    borderRadius: 6,
    fontSize: 11,
    fontWeight: "700",
    overflow: "hidden",
    paddingHorizontal: 8,
    paddingVertical: 3,
  },
  paidBadgeDone: {
    backgroundColor: COLORS.primaryLight,
    color: COLORS.primary,
  },
  paidBadgePending: {
    backgroundColor: COLORS.background,
    color: COLORS.textSecondary,
  },
  paidToggleActive: {
    backgroundColor: COLORS.primaryLight,
  },
  assignAllLink: {
    marginTop: SPACING.xs,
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
