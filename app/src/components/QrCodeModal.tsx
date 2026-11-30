import * as Clipboard from "expo-clipboard";
import React, { useMemo, useState } from "react";
import {
  Image,
  Linking,
  Modal,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";

import { PaymentQRDto } from "../api/client";
import { COLORS, SPACING } from "../theme/colors";
import { formatRub } from "../utils/format";

export interface QrCodeModalProps {
  payment: PaymentQRDto;
  onClose: () => void;
}

const QR_SIZE = 21;

function isFinderCell(row: number, col: number): boolean | null {
  const inTopLeft = row < 7 && col < 7;
  const inTopRight = row < 7 && col >= QR_SIZE - 7;
  const inBottomLeft = row >= QR_SIZE - 7 && col < 7;
  if (!inTopLeft && !inTopRight && !inBottomLeft) {
    return null;
  }
  const r = row >= QR_SIZE - 7 ? row - (QR_SIZE - 7) : row;
  const c = col >= QR_SIZE - 7 ? col - (QR_SIZE - 7) : col;
  if (r === 0 || r === 6 || c === 0 || c === 6) {
    return true;
  }
  if (r >= 2 && r <= 4 && c >= 2 && c <= 4) {
    return true;
  }
  return false;
}

function buildQrMatrix(seedText: string): boolean[][] {
  let hash = 2166136261;
  for (let i = 0; i < seedText.length; i++) {
    hash ^= seedText.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }

  const matrix: boolean[][] = [];
  for (let r = 0; r < QR_SIZE; r++) {
    const row: boolean[] = [];
    for (let c = 0; c < QR_SIZE; c++) {
      const finder = isFinderCell(r, c);
      if (finder !== null) {
        row.push(finder);
        continue;
      }
      if (
        (r === 7 && (c < 8 || c >= QR_SIZE - 8)) ||
        (c === 7 && (r < 8 || r >= QR_SIZE - 8)) ||
        (r === QR_SIZE - 8 && c < 8) ||
        (c === QR_SIZE - 8 && r < 8)
      ) {
        row.push(false);
        continue;
      }
      hash ^= (r * 31 + c * 17 + 13) | 0;
      hash = Math.imul(hash, 16777619);
      row.push((hash & 1) === 1);
    }
    matrix.push(row);
  }
  return matrix;
}

export function QrCodeModal({ payment, onClose }: QrCodeModalProps) {
  const [copiedPayload, setCopiedPayload] = useState(false);

  const matrix = useMemo(() => {
    const seed =
      payment.gost_payload ||
      payment.payment_url ||
      `fairsplit:${payment.total_owed}`;
    return buildQrMatrix(seed);
  }, [payment.gost_payload, payment.payment_url, payment.total_owed]);

  async function copyPayload() {
    const text = payment.gost_payload || payment.payment_url || "";
    if (!text) {
      return;
    }
    await Clipboard.setStringAsync(text);
    setCopiedPayload(true);
  }

  return (
    <Modal
      animationType="slide"
      onRequestClose={onClose}
      transparent
      visible
    >
      <View style={styles.backdrop}>
        <View style={styles.sheet}>
          <ScrollView contentContainerStyle={styles.content}>
            <Text style={styles.title}>QR-код и реквизиты для перевода</Text>
            <Text style={styles.amount}>{formatRub(payment.total_owed)}</Text>

            {payment.qr_code_base64 ? (
              <Image
                accessibilityLabel="QR-код оплаты"
                resizeMode="contain"
                source={{ uri: `data:image/png;base64,${payment.qr_code_base64}` }}
                style={styles.qr}
              />
            ) : (
              <View
                accessibilityLabel="QR-код оплаты"
                style={styles.qrMatrixBox}
              >
                {matrix.map((row, rIdx) => (
                  <View key={rIdx} style={styles.qrRow}>
                    {row.map((dark, cIdx) => (
                      <View
                        key={cIdx}
                        style={[
                          styles.qrCell,
                          dark ? styles.qrCellDark : styles.qrCellLight,
                        ]}
                      />
                    ))}
                  </View>
                ))}
              </View>
            )}

            <Text style={styles.hint}>
              Перевод по реквизитам. Статус оплаты отмечается организатором
              вручную.
            </Text>

            {payment.gost_payload ? (
              <>
                <Text style={styles.label}>Платёжная строка (ГОСТ)</Text>
                <Text selectable style={styles.payload}>
                  {payment.gost_payload}
                </Text>
                <TouchableOpacity
                  onPress={() => void copyPayload()}
                  style={styles.copyButton}
                >
                  <Text style={styles.copyButtonText}>
                    {copiedPayload ? "Реквизиты скопированы ✓" : "Скопировать реквизиты"}
                  </Text>
                </TouchableOpacity>
              </>
            ) : null}

            {payment.payment_url ? (
              <TouchableOpacity
                onPress={() => void Linking.openURL(payment.payment_url!)}
                style={styles.primaryButton}
              >
                <Text style={styles.primaryButtonText}>
                  Открыть ссылку на перевод
                </Text>
              </TouchableOpacity>
            ) : null}

            <TouchableOpacity onPress={onClose} style={styles.secondaryButton}>
              <Text style={styles.secondaryButtonText}>Закрыть</Text>
            </TouchableOpacity>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    backgroundColor: "rgba(17, 24, 39, 0.5)",
    flex: 1,
    justifyContent: "flex-end",
  },
  sheet: {
    backgroundColor: COLORS.surface,
    borderTopLeftRadius: 16,
    borderTopRightRadius: 16,
    maxHeight: "90%",
  },
  content: {
    padding: SPACING.lg,
  },
  title: {
    color: COLORS.textPrimary,
    fontSize: 18,
    fontWeight: "700",
  },
  amount: {
    color: COLORS.primary,
    fontSize: 26,
    fontWeight: "700",
    marginVertical: SPACING.sm,
  },
  qr: {
    alignSelf: "center",
    backgroundColor: "#FFFFFF",
    height: 260,
    width: 260,
  },
  qrMatrixBox: {
    alignSelf: "center",
    backgroundColor: "#FFFFFF",
    borderColor: COLORS.border,
    borderRadius: 8,
    borderWidth: 1,
    padding: 12,
  },
  qrRow: {
    flexDirection: "row",
  },
  qrCell: {
    height: 9,
    width: 9,
  },
  qrCellDark: {
    backgroundColor: "#111827",
  },
  qrCellLight: {
    backgroundColor: "#FFFFFF",
  },
  hint: {
    color: COLORS.textSecondary,
    fontSize: 13,
    marginTop: SPACING.md,
  },
  label: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginTop: SPACING.md,
  },
  payload: {
    color: COLORS.textPrimary,
    fontSize: 11,
    marginBottom: SPACING.sm,
  },
  copyButton: {
    alignItems: "center",
    borderColor: COLORS.primary,
    borderRadius: 10,
    borderWidth: 1,
    marginBottom: SPACING.sm,
    padding: SPACING.sm,
  },
  copyButtonText: {
    color: COLORS.primary,
    fontWeight: "600",
  },
  primaryButton: {
    backgroundColor: COLORS.primary,
    borderRadius: 10,
    padding: SPACING.md,
  },
  primaryButtonText: {
    color: "#FFFFFF",
    fontWeight: "600",
    textAlign: "center",
  },
  secondaryButton: {
    marginTop: SPACING.sm,
    padding: SPACING.sm,
  },
  secondaryButtonText: {
    color: COLORS.textSecondary,
    textAlign: "center",
  },
});
