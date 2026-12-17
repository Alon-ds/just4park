import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { auth, getToken, setToken, setUnauthorizedHandler, type AuthUser } from "@/api/client";
import { restoreSession, signIn, signInWithGoogle, type SessionDeps } from "./session";

const deps: SessionDeps = {
  getToken,
  setToken,
  devLogin: (email) => auth.devLogin(email),
  googleLogin: (idToken, nonce) => auth.googleIdToken(idToken, nonce),
  me: () => auth.me(),
};

interface AuthState {
  user: AuthUser | null;
  /** True until the saved session (if any) has been checked. */
  loading: boolean;
  sessionExpired: boolean;
  /** The server could not be reached while reopening a saved session. */
  offline: boolean;
  login: (email: string) => Promise<void>;
  loginWithGoogle: (idToken: string, nonce: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    let alive = true;
    void restoreSession(deps).then((result) => {
      if (!alive) return;
      if (result.kind === "signed_in") setUser(result.user);
      setOffline(result.kind === "offline");
      setLoading(false);
    });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      void setToken(null);
      setUser(null);
      setSessionExpired(true);
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  const login = useCallback(async (email: string) => {
    const signedIn = await signIn(deps, email);
    setUser(signedIn);
    setSessionExpired(false);
    setOffline(false);
  }, []);

  const loginWithGoogle = useCallback(async (idToken: string, nonce: string) => {
    const signedIn = await signInWithGoogle(deps, idToken, nonce);
    setUser(signedIn);
    setSessionExpired(false);
    setOffline(false);
  }, []);

  const logout = useCallback(async () => {
    await setToken(null);
    setUser(null);
    setSessionExpired(false);
  }, []);

  const value = useMemo(
    () => ({ user, loading, sessionExpired, offline, login, loginWithGoogle, logout }),
    [user, loading, sessionExpired, offline, login, loginWithGoogle, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
