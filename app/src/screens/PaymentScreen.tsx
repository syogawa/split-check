import { QrCodeModal } from "../components/QrCodeModal";
import { splitBillApi } from "../api/client";

export async function fetchPaymentView(roomCode: string, participantId: string) {
  const payment = await splitBillApi.getPaymentQr(roomCode, participantId);
  return QrCodeModal({
    payment,
    onConfirm: () => splitBillApi.confirmPayment(roomCode, participantId),
  });
}
