import React from "react";
import { Stack, useRouter, useSegments } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { ActivityIndicator, I18nManager, View, StyleSheet } from "react-native";
import * as SystemUI from "expo-system-ui";
import { colors } from "@/theme/tokens";
import { AuthProvider, useAuth } from "@/auth/AuthProvider";
import { SavedLotsProvider } from "@/saved/SavedLotsProvider";

// Force RTL for Hebrew UI
if (!I18nManager.isRTL) {
  I18nManager.allowRTL(true);
  I18nManager.forceRTL(true);
}
SystemUI.setBackgroundColorAsync(colors.bg).catch(() => {});

/** Sends signed-out users to the login screen and signed-in users away from it. */
function AuthGate({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const segments = useSegments();
  const router = useRouter();
  const onLogin = segments[0] === "login";

  React.useEffect(() => {
    if (loading) return;
    if (!user && !onLogin) router.replace("/login");
    else if (user && onLogin) router.replace("/");
  }, [user, loading, onLogin, router]);

  if (loading) {
    return (
      <View style={[styles.root, styles.center]}>
        <ActivityIndicator color={colors.text} />
      </View>
    );
  }
  return <>{children}</>;
}

export default function RootLayout() {
  return (
    <GestureHandlerRootView style={styles.root}>
      <SafeAreaProvider>
        <StatusBar style="dark" />
        <AuthProvider>
          <SavedLotsProvider>
          <AuthGate>
            <Stack
              screenOptions={{
                headerShown: false,
                contentStyle: { backgroundColor: colors.bg },
                animation: "slide_from_left",
              }}
            >
              <Stack.Screen name="(tabs)" />
              <Stack.Screen name="search" options={{ presentation: "modal", animation: "slide_from_bottom" }} />
              <Stack.Screen name="lot/[id]" options={{ animation: "slide_from_left" }} />
              <Stack.Screen name="saved" options={{ animation: "slide_from_left" }} />
              <Stack.Screen name="places" options={{ animation: "slide_from_left" }} />
              <Stack.Screen name="login" options={{ animation: "fade" }} />
            </Stack>
          </AuthGate>
          </SavedLotsProvider>
        </AuthProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg },
  center: { alignItems: "center", justifyContent: "center" },
});
