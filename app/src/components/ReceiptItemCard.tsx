import React from "react";
import { StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";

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
  onChange: (id: string, patch: Partial<EditableReceiptItem>) => void;
  onRemove: (id: string) => void;
}

export function ReceiptItemCard({ item, onChange, onRemove }: ReceiptItemCardProps) {
  const price = parseAmount(item.price) || 0;
  const quantity = parseAmount(item.quantity) || 0;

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
      {item.claimed_by.length > 0 ? (
        <Text style={styles.claimed}>
          Выбрали участников: {item.claimed_by.length}
        </Text>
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
  claimed: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginTop: SPACING.xs,
  },
});
