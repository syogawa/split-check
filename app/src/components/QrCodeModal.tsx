import React from "react";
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

export function QrCodeModal({ payment, onClose }: QrCodeModalProps) {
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
            <Text style={styles.title}>QR-код для перевода</Text>
            <Text style={styles.amount}>{formatRub(payment.total_owed)}</Text>

            <Image
              accessibilityLabel="QR-код оплаты"
              resizeMode="contain"
              source={{ uri: `data:image/png;base64,${payment.qr_code_base64}` }}
              style={styles.qr}
            />

            <Text style={styles.hint}>
              Перевод по реквизитам. Оплата не подтверждается автоматически.
            </Text>

            {payment.gost_payload ? (
              <>
                <Text style={styles.label}>Платёжная строка (ГОСТ)</Text>
                <Text selectable style={styles.payload}>
                  {payment.gost_payload}
                </Text>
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
    marginBottom: SPACING.md,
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
