import React from "react";
import {
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

import type { ParticipantDto } from "../api/client";
import { COLORS, SPACING } from "../theme/colors";
import { formatRub, parseAmount } from "../utils/format";

/** Позиция чека в редактируемом виде: числа хранятся строками из TextInput. */
export interface EditableReceiptItem {
  id: string;
  name: string;
  price: string;
  quantity: string;
  claimed_by: string[];
}

export interface ReceiptItemCardProps {
  item: EditableReceiptItem;
  participants?: ParticipantDto[];
  onChange: (id: string, patch: Partial<EditableReceiptItem>) => void;
  onRemove: (id: string) => void;
}

export function ReceiptItemCard({
  item,
  participants = [],
  onChange,
  onRemove,
}: ReceiptItemCardProps) {
  const price = parseAmount(item.price) || 0;
  const quantity = parseAmount(item.quantity) || 0;

  function countFor(participantId: string): number {
    return item.claimed_by.filter((id) => id === participantId).length;
  }

  function setCount(participantId: string, nextCount: number) {
    const rest = item.claimed_by.filter((id) => id !== participantId);
    const additions = Array.from(
      { length: Math.max(0, nextCount) },
      () => participantId
    );
    onChange(item.id, { claimed_by: [...rest, ...additions] });
  }

  function splitEquallyAll() {
    onChange(item.id, {
      claimed_by: participants.map((p) => p.id),
    });
  }

  function clearAll() {
    onChange(item.id, { claimed_by: [] });
  }

  const totalShares = item.claimed_by.length;

  return (
    <View style={styles.card}>
      <View style={styles.header}>
        <Text style={styles.title}>Позиция</Text>
        <TouchableOpacity
          onPress={() => onRemove(item.id)}
          accessibilityLabel="Удалить позицию"
        >
          <Text style={styles.remove}>Удалить</Text>
        </TouchableOpacity>
      </View>

      <Text style={styles.label}>Название</Text>
      <TextInput
        style={styles.input}
        value={item.name}
        onChangeText={(name) => onChange(item.id, { name })}
        placeholder="Например, пицца"
        placeholderTextColor={COLORS.textSecondary}
      />

      <View style={styles.row}>
        <View style={styles.field}>
          <Text style={styles.label}>Цена, ₽</Text>
          <TextInput
            style={styles.input}
            keyboardType="decimal-pad"
            value={item.price}
            onChangeText={(priceText) => onChange(item.id, { price: priceText })}
            placeholder="0"
            placeholderTextColor={COLORS.textSecondary}
          />
        </View>
        <View style={styles.field}>
          <Text style={styles.label}>Количество</Text>
          <TextInput
            style={styles.input}
            keyboardType="decimal-pad"
            value={item.quantity}
            onChangeText={(quantityText) =>
              onChange(item.id, { quantity: quantityText })
            }
            placeholder="1"
            placeholderTextColor={COLORS.textSecondary}
          />
        </View>
      </View>

      <Text style={styles.total}>Сумма: {formatRub(price * quantity)}</Text>

      {participants.length > 0 ? (
        <View style={styles.assignSection}>
          <View style={styles.assignHeader}>
            <Text style={styles.assignTitle}>
              Распределение ({totalShares > 0 ? `долей: ${totalShares}` : "не распределено"})
            </Text>
            <View style={styles.assignQuickActions}>
              <TouchableOpacity onPress={splitEquallyAll}>
                <Text style={styles.quickAction}>Поровну на всех</Text>
              </TouchableOpacity>
              {totalShares > 0 ? (
                <TouchableOpacity onPress={clearAll}>
                  <Text style={styles.quickClear}>Сбросить</Text>
                </TouchableOpacity>
              ) : null}
            </View>
          </View>

          <View style={styles.chipsWrap}>
            {participants.map((p) => {
              const count = countFor(p.id);
              const active = count > 0;
              return (
                <View
                  key={p.id}
                  style={[styles.chip, active && styles.chipActive]}
                >
                  <TouchableOpacity
                    onPress={() => setCount(p.id, active ? 0 : 1)}
                    style={styles.chipMain}
                  >
                    <Text
                      style={[styles.chipText, active && styles.chipTextActive]}
                    >
                      {p.name}
                    </Text>
                  </TouchableOpacity>
                  <View style={styles.stepper}>
                    <TouchableOpacity
                      onPress={() => setCount(p.id, count - 1)}
                      style={styles.stepBtn}
                    >
                      <Text style={styles.stepBtnText}>−</Text>
                    </TouchableOpacity>
                    <Text style={styles.stepCount}>{count}</Text>
                    <TouchableOpacity
                      onPress={() => setCount(p.id, count + 1)}
                      style={styles.stepBtn}
                    >
                      <Text style={styles.stepBtnText}>+</Text>
                    </TouchableOpacity>
                  </View>
                </View>
              );
            })}
          </View>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 12,
    borderWidth: 1,
    marginBottom: SPACING.md,
    padding: SPACING.md,
  },
  header: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: SPACING.sm,
  },
  title: {
    color: COLORS.textPrimary,
    fontSize: 16,
    fontWeight: "600",
  },
  remove: {
    color: COLORS.danger,
    fontSize: 14,
  },
  label: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginBottom: SPACING.xs,
  },
  input: {
    borderColor: COLORS.border,
    borderRadius: 8,
    borderWidth: 1,
    color: COLORS.textPrimary,
    paddingHorizontal: SPACING.sm,
    paddingVertical: SPACING.sm,
  },
  row: {
    flexDirection: "row",
    gap: SPACING.md,
    marginTop: SPACING.sm,
  },
  field: {
    flex: 1,
  },
  total: {
    color: COLORS.textPrimary,
    fontSize: 14,
    fontWeight: "600",
    marginTop: SPACING.sm,
  },
  assignSection: {
    borderTopColor: COLORS.border,
    borderTopWidth: 1,
    marginTop: SPACING.sm,
    paddingTop: SPACING.sm,
  },
  assignHeader: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: SPACING.xs,
    gap: SPACING.xs,
  },
  assignTitle: {
    color: COLORS.textSecondary,
    fontSize: 12,
    fontWeight: "600",
  },
  assignQuickActions: {
    flexDirection: "row",
    gap: SPACING.sm,
  },
  quickAction: {
    color: COLORS.primary,
    fontSize: 12,
    fontWeight: "600",
  },
  quickClear: {
    color: COLORS.textSecondary,
    fontSize: 12,
  },
  chipsWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: SPACING.xs,
    marginTop: SPACING.xs,
  },
  chip: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: COLORS.background,
    borderColor: COLORS.border,
    borderRadius: 8,
    borderWidth: 1,
    paddingLeft: SPACING.sm,
    paddingRight: 4,
    paddingVertical: 4,
    gap: SPACING.xs,
  },
  chipActive: {
    backgroundColor: COLORS.primaryLight,
    borderColor: COLORS.primary,
  },
  chipMain: {
    paddingVertical: 2,
  },
  chipText: {
    color: COLORS.textSecondary,
    fontSize: 13,
    fontWeight: "600",
  },
  chipTextActive: {
    color: COLORS.primary,
  },
  stepper: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
  },
  stepBtn: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 6,
    borderWidth: 1,
    paddingHorizontal: 6,
    paddingVertical: 2,
  },
  stepBtnText: {
    color: COLORS.textPrimary,
    fontSize: 12,
    fontWeight: "700",
  },
  stepCount: {
    color: COLORS.textPrimary,
    fontSize: 12,
    fontWeight: "600",
    minWidth: 14,
    textAlign: "center",
  },
});
