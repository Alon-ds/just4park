import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { getToken, setToken, setUnauthorizedHandler, TOKEN_KEY } from "../api/client";
import { usersApi } from "../api/services";
import type { User } from "../types";

/** What `useAuth()` gives to components: the signed-in user and the session actions. */
interface AuthState {
  /** The signed-in user, or null when signed out or still loading. */
  user: User | null;
  /** True while the profile is being loaded from a stored token. */
  loading: boolean;
  /** True when the session ended due to a 401, not an explicit logout. */
  sessionExpired: boolean;
  /** Stores the token and loads the profile. */
  login: (token: string) => Promise<User>;
  /** Clears the token and the user (explicit sign-out). */
  logout: () => void;
  /** Reloads the profile (e.g. after the roles changed). */
  refresh: () => Promise<User>;
  /** True when the signed-in user has the given role (e.g. "host"). */
  hasRole: (role: string) => boolean;
}

/** React context that carries the auth state; read it through `useAuth()`. */
const AuthContext = createContext<AuthState | null>(null);

/**
 * Keeps the session for the whole app: restores the user from the stored token,
 * reacts to sign-in in another tab (storage event) and to a 401 from the API,
 * and exposes everything through `useAuth()`.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(() => getToken() !== null);
  const [sessionExpired, setSessionExpired] = useState(false);

  // Counts profile requests so a late response from an old session is ignored.
  const profileRequest = useRef(0);

  /** Explicit sign-out: drops the token and user, without the "session expired" notice. */
  const logout = useCallback(() => {
    profileRequest.current++;
    setToken(null);
    setUser(null);
    setLoading(false);
    setSessionExpired(false);
  }, []);

  /** Called on a 401: drops the token and user and flags the session as expired. */
  const expireSession = useCallback(() => {
    profileRequest.current++;
    setToken(null);
    setUser(null);
    setLoading(false);
    setSessionExpired(true);
  }, []);

  /**
   * Loads the user for `token`. With `replacing` the old user is cleared first and a
   * failure signs out; a response that no longer matches the current session is discarded.
   */
  const loadProfile = useCallback(async (token: string, replacing: boolean) => {
    const request = ++profileRequest.current;
    const isCurrent = () => request === profileRequest.current && getToken() === token;
    if (replacing) {
      setUser(null);
      setLoading(true);
    }
    try {
      const me = await usersApi.me();
      if (!isCurrent()) throw new Error("Session changed while loading the profile");
      setUser(me);
      return me;
    } catch (error) {
      if (replacing && isCurrent()) logout();
      throw error;
    } finally {
      if (isCurrent()) setLoading(false);
    }
  }, [logout]);

  /** Stores the token, then loads the profile; signs out if the token cannot be stored. */
  const login = useCallback((token: string) => {
    setToken(token);
    setSessionExpired(false);
    if (!token || getToken() !== token) {
      logout();
      return Promise.reject(new Error("Unable to store the session token"));
    }
    return loadProfile(token, true);
  }, [loadProfile, logout]);

  /** Reloads the profile for the current token without clearing the current user. */
  const refresh = useCallback(() => {
    const token = getToken();
    if (!token) return Promise.reject(new Error("No active session"));
    return loadProfile(token, false);
  }, [loadProfile]);

  useEffect(() => {
    const requestCounter = profileRequest;
    /** Loads the user for the stored token, or signs out when there is none. */
    function restore() {
      const token = getToken();
      if (token) void loadProfile(token, true).catch(() => {});
      else logout();
    }
    /** Re-syncs the session when another tab changes the token. */
    function onStorage(event: StorageEvent) {
      if (event.storageArea === localStorage && (event.key === TOKEN_KEY || event.key === null)) {
        restore();
      }
    }
    setUnauthorizedHandler(expireSession);
    window.addEventListener("storage", onStorage);
    restore();
    return () => {
      requestCounter.current++;
      window.removeEventListener("storage", onStorage);
      setUnauthorizedHandler(null);
    };
  }, [loadProfile, logout, expireSession]);

  const value = useMemo<AuthState>(
    () => ({ user, loading, sessionExpired, login, logout, refresh, hasRole: (r) => user?.roles.includes(r) ?? false }),
    [user, loading, sessionExpired, login, logout, refresh],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/** Returns the auth state and actions; must be called inside `AuthProvider`. */
export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
