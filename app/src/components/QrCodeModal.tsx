import { PaymentQRDto } from "../api/client";
import { formatRub } from "../utils/format";

export interface QrCodeModalProps {
  payment: PaymentQRDto;
  onConfirm: () => void;
}

export function QrCodeModal({ payment, onConfirm }: QrCodeModalProps) {
  return {
    title: `Оплата для ${payment.participant_name}`,
    amountText: formatRub(payment.amount),
    qrDataUri: `data:image/png;base64,${payment.qr_code_base64}`,
    gostPayload: payment.gost_payload,
    isPaid: payment.is_paid,
    onConfirm,
  };
}
