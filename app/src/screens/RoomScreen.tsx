import { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  ScrollView,
  StyleSheet,
  Text,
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

  useEffect(() => {
    if (room && draft === null) {
      setDraft(toEditable(room.items));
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
      const updated = await splitBillApi.updateItems(
        roomId,
        ownerToken,
        items
      );
      setRoom(updated);
      setDraft(toEditable(updated.items));
      setHasUnsavedChanges(false);
      setMessage("Позиции сохранены");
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
      "Сохранить изменения позиций перед переходом к оплате?",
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

  const total = (draft ?? []).reduce((sum, item) => {
    return sum + (parseAmount(item.price) || 0) * (parseAmount(item.quantity) || 0);
  }, 0);

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Позиции чека</Text>
      <Text style={styles.subtitle}>
        Исправьте распознанные названия, цены и количество. Изменения
        сохраняются для всех гостей.
      </Text>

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
              />
            ))
          )}

          <TouchableOpacity onPress={addItem} style={styles.addButton}>
            <Text style={styles.addButtonText}>+ Добавить позицию</Text>
          </TouchableOpacity>

          <Text style={styles.total}>Итого: {formatRub(total)}</Text>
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
            <Text style={styles.nextButtonText}>Далее: оплата и ссылка →</Text>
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
    marginBottom: SPACING.lg,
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
    borderWidth: 1,
    padding: SPACING.sm,
  },
  addButtonText: {
    color: COLORS.primary,
    fontWeight: "600",
  },
  total: {
    color: COLORS.textPrimary,
    fontSize: 16,
    fontWeight: "700",
    marginTop: SPACING.md,
  },
  message: {
    color: COLORS.primary,
    fontSize: 13,
    marginTop: SPACING.sm,
  },
  error: {
    color: COLORS.danger,
    fontSize: 13,
  },
  link: {
    color: COLORS.primary,
    marginTop: SPACING.sm,
  },
  primaryButton: {
    alignItems: "center",
    backgroundColor: COLORS.primary,
    borderRadius: 10,
    marginTop: SPACING.md,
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
    fontWeight: "600",
  },
});
