import React, { useEffect, useMemo, useRef } from "react";
import * as Google from "expo-auth-session/providers/google";
import * as Crypto from "expo-crypto";
import * as WebBrowser from "expo-web-browser";
import { he } from "@/i18n/he";
import { Button } from "@/components/Button";
import { nonceFromBytes, type GoogleClientIds } from "@/auth/googleConfig";

// Lets the browser tab that Google redirects back to close and hand the result to the app.
WebBrowser.maybeCompleteAuthSession();

export interface GoogleSignInButtonProps {
  clientIds: GoogleClientIds;
  busy?: boolean;
  onIdToken: (idToken: string, nonce: string) => void;
  onProblem: () => void;
}

/** Mount only when the current platform has a client ID: the Google hook throws without one. */
export function GoogleSignInButton({ clientIds, busy, onIdToken, onProblem }: GoogleSignInButtonProps) {
  // One nonce per mounted button. The backend requires the signed token to carry the same value.
  const nonce = useMemo(() => nonceFromBytes(Crypto.getRandomBytes(16)), []);
  const [request, response, promptAsync] = Google.useIdTokenAuthRequest({
    iosClientId: clientIds.ios,
    androidClientId: clientIds.android,
    webClientId: clientIds.web,
    extraParams: { nonce },
    selectAccount: true,
  });
  const handled = useRef<unknown>(null);

  useEffect(() => {
    if (!response || handled.current === response) return;
    handled.current = response;
    if (response.type === "success") {
      // Installed apps use the code flow and receive the ID token from the token exchange.
      const idToken = response.authentication?.idToken ?? response.params?.id_token;
      if (idToken) onIdToken(idToken, nonce);
      else onProblem();
    } else if (response.type === "error") {
      onProblem();
    }
  }, [response, nonce, onIdToken, onProblem]);

  return (
    <Button
      label={he.login.google}
      variant="secondary"
      onPress={() => void promptAsync()}
      disabled={!request}
      loading={busy}
      full
    />
  );
}
