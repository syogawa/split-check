import { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

import { ReceiptItemDto, splitBillApi } from "../api/client";
import {
  EditableReceiptItem,
  ReceiptItemCard,
} from "../components/ReceiptItemCard";
import { RootStackParamList } from "../navigation/types";
import { toMessage, useOrganizerRoom } from "../store/roomStore";
import { COLORS, SPACING } from "../theme/colors";
import { formatRub, parseAmount } from "../utils/format";
import { calculateRoomSplit, fromKopecks } from "../utils/split";

type Props = NativeStackScreenProps<RootStackParamList, "Items">;

function toEditable(items: ReceiptItemDto[]): EditableReceiptItem[] {
  return items.map((item) => ({
    id: item.id,
    name: item.name,
    price: String(item.price),
    quantity: String(item.quantity),
    claimed_by: item.claimed_by,
  }));
}

export function RoomScreen({ route, navigation }: Props) {
  const { roomId, ownerToken } = route.params;
  const { room, setRoom, loading, error, refresh } = useOrganizerRoom(roomId);
  const [draft, setDraft] = useState<EditableReceiptItem[] | null>(null);
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [guestName, setGuestName] = useState("");
  const [addingGuest, setAddingGuest] = useState(false);
  const [roundToRuble, setRoundToRuble] = useState(false);

  useEffect(() => {
    if (room && draft === null) {
      setDraft(toEditable(room.items));
      setRoundToRuble(Boolean(room.round_to_ruble));
      setHasUnsavedChanges(false);
    }
  }, [room, draft]);

  function changeItem(id: string, patch: Partial<EditableReceiptItem>) {
    setDraft((previous) =>
      (previous ?? []).map((item) =>
        item.id === id ? { ...item, ...patch } : item
      )
    );
    setHasUnsavedChanges(true);
    setMessage(null);
  }

  function removeItem(id: string) {
    setDraft((previous) => (previous ?? []).filter((item) => item.id !== id));
    setHasUnsavedChanges(true);
    setMessage(null);
  }

  function addItem() {
    const id = `manual-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setDraft((previous) => [
      ...(previous ?? []),
      { id, name: "", price: "0", quantity: "1", claimed_by: [] },
    ]);
    setHasUnsavedChanges(true);
    setMessage(null);
  }

  async function handleAddGuest() {
    setMessage(null);
    if (!guestName.trim()) {
      setMessage("Введите имя участника");
      return;
    }
    setAddingGuest(true);
    try {
      await splitBillApi.createGuest(roomId, guestName.trim());
      setGuestName("");
      await refresh();
    } catch (guestError) {
      setMessage(toMessage(guestError));
    } finally {
      setAddingGuest(false);
    }
  }

  async function handleToggleRound(nextValue: boolean) {
    setRoundToRuble(nextValue);
    try {
      const updated = await splitBillApi.setRoundToRuble(roomId, nextValue);
      setRoom(updated);
    } catch (roundError) {
      setMessage(toMessage(roundError));
    }
  }

  async function saveItems(): Promise<boolean> {
    setMessage(null);
    const items: ReceiptItemDto[] = (draft ?? []).map((item) => ({
      id: item.id,
      name: item.name.trim(),
      price: parseAmount(item.price),
      quantity: parseAmount(item.quantity),
      claimed_by: item.claimed_by,
    }));

    const invalid = items.some(
      (item) =>
        !item.name ||
        !Number.isFinite(item.price) ||
        item.price < 0 ||
        !Number.isFinite(item.quantity) ||
        item.quantity <= 0
    );
    if (invalid) {
      setMessage("Проверьте название, цену и количество каждой позиции");
      return false;
    }

    setSaving(true);
    try {
      await splitBillApi.setRoundToRuble(roomId, roundToRuble);
      const updated = await splitBillApi.updateItems(
        roomId,
        ownerToken,
        items
      );
      setRoom(updated);
      setDraft(toEditable(updated.items));
      setHasUnsavedChanges(false);
      setMessage("Позиции и распределение сохранены");
      return true;
    } catch (saveError) {
      setMessage(toMessage(saveError));
      return false;
    } finally {
      setSaving(false);
    }
  }

  function handleNext() {
    if (!hasUnsavedChanges) {
      navigation.navigate("Payment", route.params);
      return;
    }
    Alert.alert(
      "Несохранённые изменения",
      "Сохранить изменения перед переходом к итогам и оплате?",
      [
        { text: "Отмена", style: "cancel" },
        {
          text: "Не сохранять",
          style: "destructive",
          onPress: () => navigation.navigate("Payment", route.params),
        },
        {
          text: "Сохранить и перейти",
          onPress: () => {
            void saveItems().then((ok) => {
              if (ok) {
                navigation.navigate("Payment", route.params);
              }
            });
          },
        },
      ]
    );
  }

  const participants = room?.participants ?? [];

  const liveSplit = useMemo(() => {
    const parsedItems: ReceiptItemDto[] = (draft ?? []).map((item) => ({
      id: item.id,
      name: item.name,
      price: Number.isFinite(parseAmount(item.price))
        ? parseAmount(item.price)
        : 0,
      quantity: Number.isFinite(parseAmount(item.quantity))
        ? parseAmount(item.quantity)
        : 0,
      claimed_by: item.claimed_by,
    }));
    return calculateRoomSplit(parsedItems, participants, roundToRuble);
  }, [draft, participants, roundToRuble]);

  return (
    <ScrollView
      contentContainerStyle={styles.container}
      keyboardShouldPersistTaps="handled"
    >
      <Text style={styles.title}>Позиции и распределение</Text>
      <Text style={styles.subtitle}>
        Комната {roomId}. Редактируйте позиции, добавляйте участников и
        распределяйте доли (поровну, по долям или по количеству).
      </Text>

      <View style={styles.participantsBox}>
        <Text style={styles.sectionTitle}>Участники ({participants.length})</Text>
        <View style={styles.participantTags}>
          {participants.map((p, index) => (
            <View key={p.id} style={styles.participantTag}>
              <Text style={styles.participantTagText}>
                {p.name}
                {index === 0 ? " (организатор)" : ""}:{" "}
                {formatRub(
                  fromKopecks(liveSplit.amountsKopecks[p.id] ?? 0)
                )}
              </Text>
            </View>
          ))}
        </View>
        <View style={styles.guestRow}>
          <TextInput
            onChangeText={setGuestName}
            placeholder="Имя участника"
            placeholderTextColor={COLORS.textSecondary}
            style={styles.guestInput}
            value={guestName}
          />
          <TouchableOpacity
            disabled={addingGuest}
            onPress={() => void handleAddGuest()}
            style={styles.guestAddBtn}
          >
            <Text style={styles.guestAddBtnText}>
              {addingGuest ? "…" : "+ Участник"}
            </Text>
          </TouchableOpacity>
        </View>
      </View>

      <View style={styles.roundRow}>
        <View style={styles.roundInfo}>
          <Text style={styles.roundTitle}>Округлять до рубля</Text>
          <Text style={styles.roundSubtitle}>
            Доли гостей округляются до целого ₽, остаток в копейках — на
            организатора
          </Text>
        </View>
        <Switch
          onValueChange={(val) => void handleToggleRound(val)}
          value={roundToRuble}
        />
      </View>

      {loading && draft === null ? (
        <ActivityIndicator color={COLORS.primary} />
      ) : error && draft === null ? (
        <View>
          <Text style={styles.error}>Не удалось загрузить комнату: {error}</Text>
          <TouchableOpacity onPress={() => void refresh()}>
            <Text style={styles.link}>Повторить</Text>
          </TouchableOpacity>
        </View>
      ) : (
        <View>
          {(draft ?? []).length === 0 ? (
            <View style={styles.empty}>
              <Text style={styles.emptyText}>
                Позиций нет. Нажмите «Добавить позицию».
              </Text>
            </View>
          ) : (
            (draft ?? []).map((item) => (
              <ReceiptItemCard
                item={item}
                key={item.id}
                onChange={changeItem}
                onRemove={removeItem}
                participants={participants}
              />
            ))
          )}

          <TouchableOpacity onPress={addItem} style={styles.addButton}>
            <Text style={styles.addButtonText}>+ Добавить позицию</Text>
          </TouchableOpacity>

          <Text style={styles.total}>
            Итого: {formatRub(fromKopecks(liveSplit.totalKopecks))}
          </Text>
          {roundToRuble && liveSplit.roundingDeltaKopecks !== 0 ? (
            <Text style={styles.roundingHint}>
              Корректировка округления на организатора:{" "}
              {liveSplit.roundingDeltaKopecks > 0 ? "+" : ""}
              {formatRub(fromKopecks(liveSplit.roundingDeltaKopecks))}
            </Text>
          ) : null}
          {message ? <Text style={styles.message}>{message}</Text> : null}

          <TouchableOpacity
            disabled={saving}
            onPress={() => void saveItems()}
            style={[styles.primaryButton, saving && styles.disabledButton]}
          >
            {saving ? (
              <ActivityIndicator color="#FFFFFF" />
            ) : (
              <Text style={styles.primaryButtonText}>Сохранить позиции</Text>
            )}
          </TouchableOpacity>

          <TouchableOpacity
            disabled={saving}
            onPress={handleNext}
            style={styles.nextButton}
          >
            <Text style={styles.nextButtonText}>Далее: итоги и оплата →</Text>
          </TouchableOpacity>
        </View>
      )}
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
    marginBottom: SPACING.md,
  },
  participantsBox: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 12,
    borderWidth: 1,
    marginBottom: SPACING.md,
    padding: SPACING.md,
  },
  sectionTitle: {
    color: COLORS.textPrimary,
    fontSize: 15,
    fontWeight: "700",
    marginBottom: SPACING.xs,
  },
  participantTags: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: SPACING.xs,
    marginBottom: SPACING.sm,
  },
  participantTag: {
    backgroundColor: COLORS.primaryLight,
    borderRadius: 8,
    paddingHorizontal: SPACING.sm,
    paddingVertical: 4,
  },
  participantTagText: {
    color: COLORS.primary,
    fontSize: 12,
    fontWeight: "600",
  },
  guestRow: {
    flexDirection: "row",
    gap: SPACING.sm,
  },
  guestInput: {
    backgroundColor: COLORS.background,
    borderColor: COLORS.border,
    borderRadius: 8,
    borderWidth: 1,
    color: COLORS.textPrimary,
    flex: 1,
    paddingHorizontal: SPACING.sm,
    paddingVertical: SPACING.xs,
  },
  guestAddBtn: {
    alignItems: "center",
    backgroundColor: COLORS.primary,
    borderRadius: 8,
    justifyContent: "center",
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.xs,
  },
  guestAddBtnText: {
    color: "#FFFFFF",
    fontSize: 13,
    fontWeight: "600",
  },
  roundRow: {
    alignItems: "center",
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 12,
    borderWidth: 1,
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: SPACING.md,
    padding: SPACING.md,
  },
  roundInfo: {
    flex: 1,
    paddingRight: SPACING.sm,
  },
  roundTitle: {
    color: COLORS.textPrimary,
    fontSize: 14,
    fontWeight: "600",
  },
  roundSubtitle: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginTop: 2,
  },
  empty: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 12,
    borderWidth: 1,
    padding: SPACING.lg,
  },
  emptyText: {
    color: COLORS.textSecondary,
    textAlign: "center",
  },
  addButton: {
    alignItems: "center",
    borderColor: COLORS.primary,
    borderRadius: 10,
    borderStyle: "dashed",
    borderWidth: 1,
    marginBottom: SPACING.md,
    padding: SPACING.sm,
  },
  addButtonText: {
    color: COLORS.primary,
    fontWeight: "600",
  },
  total: {
    color: COLORS.textPrimary,
    fontSize: 18,
    fontWeight: "700",
    marginBottom: SPACING.xs,
  },
  roundingHint: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginBottom: SPACING.sm,
  },
  message: {
    color: COLORS.primary,
    fontSize: 13,
    marginBottom: SPACING.sm,
  },
  error: {
    color: COLORS.danger,
    marginBottom: SPACING.sm,
  },
  link: {
    color: COLORS.primary,
    fontWeight: "600",
  },
  primaryButton: {
    alignItems: "center",
    backgroundColor: COLORS.primary,
    borderRadius: 10,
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
  nextButton: {
    alignItems: "center",
    marginTop: SPACING.md,
    padding: SPACING.sm,
  },
  nextButtonText: {
    color: COLORS.primary,
    fontSize: 15,
    fontWeight: "600",
  },
});
