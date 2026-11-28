import { NativeStackScreenProps } from "@react-navigation/native-stack";
import * as ImagePicker from "expo-image-picker";
import React, { useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";

import { ApiError, splitBillApi } from "../api/client";
import { RootStackParamList } from "../navigation/types";
import { toMessage, useOrganizerRoom } from "../store/roomStore";
import { COLORS, SPACING } from "../theme/colors";
import { formatRub } from "../utils/format";

interface OcrFailure {
  message: string;
  code?: string;
  retryable?: boolean;
}

type Props = NativeStackScreenProps<RootStackParamList, "Receipt">;

export function ReceiptScreen({ route, navigation }: Props) {
  const { roomId, ownerToken } = route.params;
  const { room, loading, error, refresh } = useOrganizerRoom(roomId);
  const [uploading, setUploading] = useState(false);
  const [ocrFailure, setOcrFailure] = useState<OcrFailure | null>(null);
  const [photoName, setPhotoName] = useState<string | null>(null);

  async function pickAndUploadReceipt() {
    setOcrFailure(null);
    const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!permission.granted) {
      setOcrFailure({
        message: "Разрешите доступ к галерее, чтобы загрузить фото чека",
      });
      return;
    }

    const result = await ImagePicker.launchImageLibraryAsync({
      allowsEditing: false,
      mediaTypes: ImagePicker.MediaTypeOptions.Images,
      quality: 0.8,
    });
    if (result.canceled || result.assets.length === 0) {
      return;
    }

    const asset = result.assets[0];
    setPhotoName(asset.fileName ?? "receipt.jpg");
    setUploading(true);
    try {
      const updated = await splitBillApi.uploadReceipt(roomId, ownerToken, {
        uri: asset.uri,
        name: asset.fileName ?? `receipt-${Date.now()}.jpg`,
        type: asset.mimeType ?? "image/jpeg",
      });
      await refresh();
      if (updated.items.length === 0) {
        setOcrFailure({
          message: "Распознавание вернуло пустой список позиций. Введите их вручную.",
        });
      }
    } catch (uploadFailure) {
      const apiError =
        uploadFailure instanceof ApiError ? uploadFailure : null;
      setOcrFailure({
        message: apiError?.message ?? toMessage(uploadFailure),
        code: apiError?.code,
        retryable: apiError?.retryable,
      });
    } finally {
      setUploading(false);
    }
  }

  const items = room?.items ?? [];

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Фото чека</Text>
      <Text style={styles.subtitle}>Комната {roomId}</Text>

      <TouchableOpacity
        disabled={uploading}
        onPress={() => void pickAndUploadReceipt()}
        style={[styles.primaryButton, uploading && styles.disabledButton]}
      >
        {uploading ? (
          <ActivityIndicator color="#FFFFFF" />
        ) : (
          <Text style={styles.primaryButtonText}>Загрузить фото чека</Text>
        )}
      </TouchableOpacity>
      {photoName ? (
        <Text style={styles.photoName}>Файл: {photoName}</Text>
      ) : null}

      <Text style={styles.sectionTitle}>Распознанные позиции</Text>
      {ocrFailure ? (
        <View style={styles.failureCard}>
          <Text style={styles.failureTitle}>Не удалось распознать чек</Text>
          <Text style={styles.failureMessage}>{ocrFailure.message}</Text>
          <Text style={styles.failureNote}>
            {ocrFailure.retryable
              ? "Это похоже на временную проблему сервиса распознавания."
              : "Попробуйте другое фото или введите позиции вручную."}
            {"\n"}Позиции в комнате не были изменены.
          </Text>
          {ocrFailure.code ? (
            <Text style={styles.failureCode}>Код ошибки: {ocrFailure.code}</Text>
          ) : null}
          <View style={styles.failureActions}>
            <TouchableOpacity
              disabled={uploading}
              onPress={() => void pickAndUploadReceipt()}
              style={styles.failureButton}
            >
              <Text style={styles.failureButtonText}>Повторить</Text>
            </TouchableOpacity>
            <TouchableOpacity
              onPress={() => navigation.navigate("Items", route.params)}
              style={[styles.failureButton, styles.failureButtonSecondary]}
            >
              <Text style={styles.failureButtonTextSecondary}>Ввести вручную</Text>
            </TouchableOpacity>
          </View>
        </View>
      ) : loading ? (
        <ActivityIndicator color={COLORS.primary} />
      ) : error ? (
        <View>
          <Text style={styles.error}>Не удалось загрузить комнату: {error}</Text>
          <TouchableOpacity onPress={() => void refresh()}>
            <Text style={styles.link}>Повторить</Text>
          </TouchableOpacity>
        </View>
      ) : items.length === 0 ? (
        <View style={styles.empty}>
          <Text style={styles.emptyTitle}>Позиций пока нет</Text>
          <Text style={styles.emptyText}>
            Загрузите фото чека или добавьте позиции вручную.
          </Text>
          <TouchableOpacity
            onPress={() => navigation.navigate("Items", route.params)}
            style={styles.secondaryButton}
          >
            <Text style={styles.secondaryButtonText}>Добавить вручную</Text>
          </TouchableOpacity>
        </View>
      ) : (
        <View>
          {items.map((item) => (
            <View key={item.id} style={styles.itemRow}>
              <Text style={styles.itemName}>{item.name}</Text>
              <Text style={styles.itemMeta}>
                {item.quantity} × {formatRub(item.price)} ={" "}
                {formatRub(item.price * item.quantity)}
              </Text>
            </View>
          ))}
          <TouchableOpacity
            onPress={() => navigation.navigate("Items", route.params)}
            style={styles.secondaryButton}
          >
            <Text style={styles.secondaryButtonText}>Редактировать позиции</Text>
          </TouchableOpacity>
        </View>
      )}

      <TouchableOpacity
        onPress={() => navigation.navigate("Payment", route.params)}
        style={styles.nextButton}
      >
        <Text style={styles.nextButtonText}>Далее: оплата и ссылка →</Text>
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
  photoName: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginTop: SPACING.sm,
  },
  sectionTitle: {
    color: COLORS.textPrimary,
    fontSize: 16,
    fontWeight: "700",
    marginTop: SPACING.lg,
  },
  failureCard: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.danger,
    borderRadius: 12,
    borderWidth: 1,
    marginTop: SPACING.md,
    padding: SPACING.md,
  },
  failureTitle: {
    color: COLORS.danger,
    fontSize: 16,
    fontWeight: "700",
  },
  failureMessage: {
    color: COLORS.textPrimary,
    fontSize: 14,
    marginTop: SPACING.sm,
  },
  failureNote: {
    color: COLORS.textSecondary,
    fontSize: 12,
    marginTop: SPACING.sm,
  },
  failureCode: {
    color: COLORS.textSecondary,
    fontSize: 11,
    marginTop: SPACING.sm,
  },
  failureActions: {
    flexDirection: "row",
    gap: SPACING.sm,
    marginTop: SPACING.md,
  },
  failureButton: {
    alignItems: "center",
    backgroundColor: COLORS.primary,
    borderRadius: 8,
    flex: 1,
    padding: SPACING.sm,
  },
  failureButtonSecondary: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.primary,
    borderWidth: 1,
  },
  failureButtonText: {
    color: "#FFFFFF",
    fontSize: 13,
    fontWeight: "600",
  },
  failureButtonTextSecondary: {
    color: COLORS.primary,
    fontSize: 13,
    fontWeight: "600",
  },
  error: {
    color: COLORS.danger,
    fontSize: 13,
    marginTop: SPACING.sm,
  },
  empty: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 12,
    borderStyle: "dashed",
    borderWidth: 1,
    marginTop: SPACING.md,
    padding: SPACING.lg,
  },
  emptyTitle: {
    color: COLORS.textPrimary,
    fontWeight: "600",
  },
  emptyText: {
    color: COLORS.textSecondary,
    fontSize: 13,
    marginVertical: SPACING.sm,
  },
  itemRow: {
    backgroundColor: COLORS.surface,
    borderColor: COLORS.border,
    borderRadius: 10,
    borderWidth: 1,
    marginTop: SPACING.sm,
    padding: SPACING.md,
  },
  itemName: {
    color: COLORS.textPrimary,
    fontWeight: "600",
  },
  itemMeta: {
    color: COLORS.textSecondary,
    fontSize: 13,
    marginTop: SPACING.xs,
  },
  secondaryButton: {
    alignItems: "center",
    borderColor: COLORS.primary,
    borderRadius: 10,
    borderWidth: 1,
    marginTop: SPACING.md,
    padding: SPACING.sm,
  },
  secondaryButtonText: {
    color: COLORS.primary,
    fontWeight: "600",
  },
  link: {
    color: COLORS.primary,
    marginTop: SPACING.sm,
  },
  nextButton: {
    alignItems: "center",
    marginTop: SPACING.lg,
    padding: SPACING.sm,
  },
  nextButtonText: {
    color: COLORS.primary,
    fontSize: 15,
    fontWeight: "600",
  },
});
