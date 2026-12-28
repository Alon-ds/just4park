import React, { useState } from "react";
import { View, Text, TextInput, StyleSheet, KeyboardAvoidingView, Platform } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space } from "@/theme/tokens";
import { he } from "@/i18n/he";
import { Button } from "@/components/Button";
import { useAuth } from "@/auth/AuthProvider";
import { googleClientIds, googleSignInAvailable } from "@/auth/googleConfig";
import { GoogleSignInButton } from "@/components/GoogleSignInButton";
import type { ApiError } from "@/api/client";

// The backend only offers this login when it runs with ENV=dev; real servers answer 404.
const DEV_LOGIN = __DEV__ || process.env.EXPO_PUBLIC_DEV_LOGIN === "true";

function loginError(err: unknown): string {
  const { status, code } = (err as Partial<ApiError> | null) ?? {};
  if (code === "GOOGLE_LOGIN_UNAVAILABLE") return he.login.googleUnavailable;
  if (code === "GOOGLE_TOKEN_INVALID") return status === 403 ? he.login.emailUnverified : he.login.googleFailed;
  if (status === 404) return he.login.notAvailable;
  if (status === undefined) return he.login.offline;
  return he.login.failed;
}

export default function LoginScreen() {
  const insets = useSafeAreaInsets();
  const { login, loginWithGoogle, sessionExpired, offline } = useAuth();
  const clientIds = React.useMemo(() => googleClientIds(), []);
  const googleAvailable = googleSignInAvailable(clientIds, Platform.OS);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!email.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await login(email);
    } catch (err) {
      setError(loginError(err));
    } finally {
      setBusy(false);
    }
  };

  const submitGoogle = React.useCallback(
    async (idToken: string, nonce: string) => {
      setBusy(true);
      setError(null);
      try {
        await loginWithGoogle(idToken, nonce);
      } catch (err) {
        setError(loginError(err));
      } finally {
        setBusy(false);
      }
    },
    [loginWithGoogle],
  );
  const googleProblem = React.useCallback(() => setError(he.login.googleFailed), []);

  return (
    <KeyboardAvoidingView
      style={[styles.root, { paddingTop: insets.top + space[8] }]}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <Text style={styles.title}>{he.login.title}</Text>
      {sessionExpired && <Text style={styles.note}>{he.login.sessionExpired}</Text>}
      {offline && <Text style={styles.note}>{he.login.offline}</Text>}

      {googleAvailable && (
        <GoogleSignInButton clientIds={clientIds} busy={busy} onIdToken={submitGoogle} onProblem={googleProblem} />
      )}

      {DEV_LOGIN && (
        <View style={styles.form}>
          <Text style={styles.label}>{he.login.emailLabel}</Text>
          <TextInput
            value={email}
            onChangeText={setEmail}
            style={styles.input}
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            textAlign="right"
            accessibilityLabel={he.login.emailLabel}
            onSubmitEditing={submit}
          />
          <Button label={he.login.devSubmit} onPress={submit} loading={busy} disabled={!email.trim()} full />
          <Text style={styles.hint}>{he.login.devHint}</Text>
        </View>
      )}
      {error && <Text style={styles.error} accessibilityRole="alert">{error}</Text>}
      {!googleAvailable && !DEV_LOGIN && <Text style={styles.hint}>{he.login.notConfigured}</Text>}
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg, paddingHorizontal: space[5], gap: space[4] },
  title: { fontSize: 28, fontWeight: "700", color: colors.text, textAlign: "right" },
  note: { fontSize: 14, color: colors.textSecondary, textAlign: "right" },
  form: { gap: space[3] },
  label: { fontSize: 13, color: colors.textSecondary, textAlign: "right" },
  input: {
    fontSize: 16, color: colors.text, backgroundColor: colors.surfaceRaised,
    borderRadius: radius.md, paddingHorizontal: space[3], minHeight: 48,
  },
  hint: { fontSize: 12, color: colors.textTertiary, textAlign: "right" },
  error: { fontSize: 14, color: colors.text, textAlign: "right" },
});
