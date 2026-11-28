import { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

import { PaymentDetailsPayload, splitBillApi } from "../api/client";
import { RootStackParamList } from "../navigation/types";
import {
  clearSession,
  loadSession,
  OrganizerSession,
  saveSession,
  toMessage,
} from "../store/roomStore";
import { COLORS, SPACING } from "../theme/colors";

const emptyDetails: PaymentDetailsPayload = {
  recipient_name: "",
  personal_acc: "",
  bank_name: "",
  bic: "",
  corresp_acc: "",
  purpose: "Возврат долга по чеку (FairSplit)",
};

type Props = NativeStackScreenProps<RootStackParamList, "Home">;

export function HomeScreen({ navigation }: Props) {
  const [ownerName, setOwnerName] = useState("");
  const [details, setDetails] = useState<PaymentDetailsPayload>(emptyDetails);
  const [paymentUrl, setPaymentUrl] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedSession, setSavedSession] = useState<OrganizerSession | null>(null);

  useEffect(() => {
    void loadSession().then(setSavedSession);
  }, []);

  function updateDetail(key: keyof PaymentDetailsPayload, value: string) {
    setDetails((previous) => ({ ...previous, [key]: value }));
  }

  async function createRoom() {
    setError(null);

    if (!ownerName.trim()) {
      setError("Укажите имя организатора");
      return;
    }
    if (
      !details.recipient_name.trim() ||
      !details.personal_acc.trim() ||
      !details.bank_name.trim() ||
      !details.bic.trim() ||
      !details.corresp_acc.trim()
    ) {
      setError("Заполните все реквизиты получателя");
      return;
    }
    if (paymentUrl.trim() && !/^https?:\/\//i.test(paymentUrl.trim())) {
      setError("Ссылка на перевод должна начинаться с http:// или https://");
      return;
    }

    setCreating(true);
    try {
      const created = await splitBillApi.createRoom(
        ownerName.trim(),
        {
          ...details,
          recipient_name: details.recipient_name.trim(),
          personal_acc: details.personal_acc.trim(),
          bank_name: details.bank_name.trim(),
          bic: details.bic.trim(),
          corresp_acc: details.corresp_acc.trim(),
          purpose: details.purpose?.trim() || null,
        },
        paymentUrl.trim() || null
      );
      const session: OrganizerSession = {
        roomId: created.room_id,
        ownerParticipantId: created.owner_participant_id,
        ownerToken: created.owner_token,
        shareUrl: created.share_url,
      };
      await saveSession(session);
      setSavedSession(session);
      navigation.replace("Receipt", session);
    } catch (createError) {
      setError(toMessage(createError));
    } finally {
      setCreating(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
      <Text style={styles.title}>Новый разделённый чек</Text>
      <Text style={styles.subtitle}>
        Создайте комнату, загрузите фото чека и отправьте ссылку гостям.
      </Text>

      {savedSession ? (
        <View style={styles.savedSession}>
          <Text style={styles.savedTitle}>
            Прошлая комната: {savedSession.roomId}
          </Text>
          <View style={styles.row}>
            <TouchableOpacity
              onPress={() => navigation.navigate("Receipt", savedSession)}
              style={styles.linkButton}
            >
              <Text style={styles.linkButtonText}>Продолжить</Text>
            </TouchableOpacity>
            <TouchableOpacity
              onPress={() => {
                void clearSession().then(() => setSavedSession(null));
              }}
              style={styles.linkButton}
            >
              <Text style={styles.linkButtonText}>Забыть</Text>
            </TouchableOpacity>
          </View>
        </View>
      ) : null}

      <Text style={styles.label}>Имя организатора</Text>
      <TextInput
        onChangeText={setOwnerName}
        placeholder="Алексей"
        placeholderTextColor={COLORS.textSecondary}
        style={styles.input}
        value={ownerName}
      />

      <Text style={styles.sectionTitle}>Реквизиты для переводов</Text>
      <Text style={styles.label}>Получатель</Text>
      <TextInput
        onChangeText={(value) => updateDetail("recipient_name", value)}
        placeholder="Иван Иванович И."
        placeholderTextColor={COLORS.textSecondary}
        style={styles.input}
        value={details.recipient_name ?? ""}
      />
      <Text style={styles.label}>Лицевой счёт</Text>
      <TextInput
        keyboardType="numeric"
        onChangeText={(value) => updateDetail("personal_acc", value)}
        placeholder="40817810099910004312"
        placeholderTextColor={COLORS.textSecondary}
        style={styles.input}
        value={details.personal_acc}
      />
      <Text style={styles.label}>Банк получателя</Text>
      <TextInput
        onChangeText={(value) => updateDetail("bank_name", value)}
        placeholder="ПАО Сбербанк"
        placeholderTextColor={COLORS.textSecondary}
        style={styles.input}
        value={details.bank_name}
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
      <Text style={styles.label}>Корреспондентский счёт</Text>
      <TextInput
        keyboardType="numeric"
        onChangeText={(value) => updateDetail("corresp_acc", value)}
        placeholder="30101810400000000225"
        placeholderTextColor={COLORS.textSecondary}
        style={styles.input}
        value={details.corresp_acc}
      />
      <Text style={styles.label}>Назначение платежа</Text>
      <TextInput
        onChangeText={(value) => updateDetail("purpose", value)}
        placeholder="Возврат долга по чеку"
        placeholderTextColor={COLORS.textSecondary}
        style={styles.input}
        value={details.purpose ?? ""}
      />

      <Text style={styles.sectionTitle}>Ссылка на перевод (необязательно)</Text>
      <TextInput
        autoCapitalize="none"
        keyboardType="url"
        onChangeText={setPaymentUrl}
        placeholder="https://pay.example.com/transfer/abc123"
        placeholderTextColor={COLORS.textSecondary}
        style={styles.input}
        value={paymentUrl}
      />

      {error ? <Text style={styles.error}>{error}</Text> : null}

      <TouchableOpacity
        disabled={creating}
        onPress={() => void createRoom()}
        style={[styles.primaryButton, creating && styles.disabledButton]}
      >
        {creating ? (
          <ActivityIndicator color="#FFFFFF" />
        ) : (
          <Text style={styles.primaryButtonText}>Создать комнату</Text>
        )}
      </TouchableOpacity>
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
    marginBottom: SPACING.lg,
  },
  savedSession: {
    backgroundColor: COLORS.primaryLight,
    borderRadius: 12,
    marginBottom: SPACING.lg,
    padding: SPACING.md,
  },
  savedTitle: {
    color: COLORS.textPrimary,
    fontWeight: "600",
    marginBottom: SPACING.sm,
  },
  row: {
    flexDirection: "row",
    gap: SPACING.lg,
  },
  linkButton: {
    paddingVertical: SPACING.xs,
  },
  linkButtonText: {
    color: COLORS.primary,
    fontWeight: "600",
  },
  sectionTitle: {
    color: COLORS.textPrimary,
    fontSize: 16,
    fontWeight: "700",
    marginTop: SPACING.lg,
  },
  label: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginBottom: SPACING.xs,
    marginTop: SPACING.md,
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
  error: {
    color: COLORS.danger,
    marginTop: SPACING.md,
  },
  primaryButton: {
    alignItems: "center",
    backgroundColor: COLORS.primary,
    borderRadius: 10,
    marginTop: SPACING.lg,
    padding: SPACING.md,
  },
  disabledButton: {
    opacity: 0.6,
  },
  primaryButtonText: {
    color: "#FFFFFF",
    fontSize: 16,
    fontWeight: "600",
  },
});
