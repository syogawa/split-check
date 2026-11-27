# Мобильный клиент SplitBill (LeCodes)

Исходный код мобильного приложения расположен в `app/src/`:

- `api/client.ts` — типизированный клиент для взаимодействия с backend API (`/api/v1`), адрес задаётся через `EXPO_PUBLIC_API_URL` (по умолчанию `http://localhost:8000/api/v1`).
- `screens/` — экраны приложения (`HomeScreen.tsx`, `RoomScreen.tsx`, `PaymentScreen.tsx`).
- `components/` — переиспользуемые UI-компоненты (`ReceiptItemCard.tsx`, `QrCodeModal.tsx`).
- `store/roomStore.ts` — состояние комнаты и операции выбора позиций.
- `theme/colors.ts` и `utils/format.ts` — палитра, отступы, форматирование сумм и нормализация кода комнаты.
