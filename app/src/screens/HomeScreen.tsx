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

import { splitBillApi } from "../api/client";
import { RootStackParamList } from "../navigation/types";
import {
  clearSession,
  loadPaymentSettings,
  loadSession,
  OrganizerSession,
  saveSession,
  toMessage,
} from "../store/roomStore";
import { COLORS, SPACING } from "../theme/colors";

type Props = NativeStackScreenProps<RootStackParamList, "Home">;

export function HomeScreen({ navigation }: Props) {
  const [ownerName, setOwnerName] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedSession, setSavedSession] = useState<OrganizerSession | null>(null);

  useEffect(() => {
    void loadSession().then(setSavedSession);
  }, []);

  async function createRoom() {
    setError(null);

    if (!ownerName.trim()) {
      setError("Укажите имя организатора");
      return;
    }

    setCreating(true);
    try {
      const savedPayment = await loadPaymentSettings();
      const initialDetails =
        savedPayment?.mode === "gost" ? savedPayment.paymentDetails : null;
      const initialUrl = savedPayment?.paymentUrl?.trim() || null;

      const created = await splitBillApi.createRoom(
        ownerName.trim(),
        initialDetails,
        initialUrl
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
        Создайте комнату, загрузите фото чека и отправьте ссылку гостям. Реквизиты
        для перевода можно будет указать на этапе оплаты.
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
