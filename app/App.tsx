import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { StatusBar } from "expo-status-bar";
import React from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { RootStackParamList } from "./src/navigation/types";
import { HomeScreen } from "./src/screens/HomeScreen";
import { PaymentScreen } from "./src/screens/PaymentScreen";
import { ReceiptScreen } from "./src/screens/ReceiptScreen";
import { RoomScreen } from "./src/screens/RoomScreen";

const Stack = createNativeStackNavigator<RootStackParamList>();

export default function App() {
  return (
    <SafeAreaProvider>
      <NavigationContainer>
        <StatusBar style="dark" />
        <Stack.Navigator>
          <Stack.Screen
            component={HomeScreen}
            name="Home"
            options={{ title: "FairSplit — организатор" }}
          />
          <Stack.Screen
            component={ReceiptScreen}
            name="Receipt"
            options={{ title: "Добавление чека" }}
          />
          <Stack.Screen
            component={RoomScreen}
            name="Items"
            options={{ title: "Позиции и распределение" }}
          />
          <Stack.Screen
            component={PaymentScreen}
            name="Payment"
            options={{ title: "Итоги и оплата" }}
          />
        </Stack.Navigator>
      </NavigationContainer>
    </SafeAreaProvider>
  );
}
