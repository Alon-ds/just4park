/**
 * Shared HTTP layer of the React app (runs in the browser).
 *
 * It holds the prefix of each backend service (`API`), the sign-in token in localStorage, and
 * one axios instance (`http`) used by every call in services.ts:
 *   - the request interceptor adds `Authorization: Bearer <token>` and gives every GET a
 *     20-second timeout (uploads and long actions are not limited);
 *   - the response interceptor reports a 401 for the current token, so the app signs out;
 *   - errorCode, errorStatus and errorMessage turn a failed call into a code, a status or a
 *     Hebrew message for the user.
 *
 * The prefixes are public. In development the Vite proxy removes the prefix and forwards the
 * request to the matching service (see vite.config.ts).
 */

import axios, { AxiosError } from "axios";
import { errorCodes, he } from "../i18n/he";
import type { ApiErrorBody } from "../types";

/**
 * Public API prefixes, one per backend service. The Vite dev proxy maps each
 * prefix to its service and strips it (see vite.config.ts).
 */
export const API = {
  users: "/api/users",
  lots: "/api/lots",
  marketplace: "/api/marketplace",
  assistant: "/api/assistant",
  appeals: "/api/appeals",
  cv: "/api/cv",
} as const;

/** localStorage key that holds the sign-in token. */
export const TOKEN_KEY = "j4p_token";

/** Returns the stored sign-in token, or null if none or storage is unavailable. */
export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

/** Stores the token, or removes it when `token` is null. Storage errors are ignored. */
export function setToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
}

let onUnauthorized: (() => void) | null = null;
/** AuthProvider registers its logout here so a 401 for the current token clears the session. */
export function setUnauthorizedHandler(fn: (() => void) | null): void {
  onUnauthorized = fn;
}

/** Shared axios instance: adds the bearer token and read timeout, and reports 401s. */
export const http = axios.create();

/** Reads give up after this long so an unreachable backend ends in an error, not an endless spinner. */
export const READ_TIMEOUT_MS = 20_000;

// Request: add the read timeout for GETs and the Authorization header.
http.interceptors.request.use((config) => {
  // Only GETs: uploads and long-running actions (AI extraction, bookings) keep no limit.
  if ((config.method ?? "get").toLowerCase() === "get" && !config.timeout) config.timeout = READ_TIMEOUT_MS;
  const token = getToken();
  if (token) config.headers.set("Authorization", `Bearer ${token}`);
  return config;
});

// Response: a 401 for the token we sent means the session expired, so sign out.
http.interceptors.response.use(
  (r) => r,
  (error: unknown) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      const token = getToken();
      if (token && error.config?.headers.Authorization === `Bearer ${token}`) onUnauthorized?.();
    }
    return Promise.reject(error);
  },
);

/** Backend error code from the response body (e.g. "NOT_AVAILABLE"), or null. */
export function errorCode(error: unknown): string | null {
  if (!axios.isAxiosError(error)) return null;
  return (error as AxiosError<ApiErrorBody>).response?.data?.error?.code ?? null;
}

/** HTTP status of a failed request, or null when there was no response. */
export function errorStatus(error: unknown): number | null {
  return axios.isAxiosError(error) ? (error.response?.status ?? null) : null;
}

/** User-facing Hebrew message for an API failure. */
export function errorMessage(error: unknown): string {
  const code = errorCode(error);
  if (code && errorCodes[code]) return errorCodes[code];
  if (axios.isAxiosError(error)) {
    if (!error.response) return he.common.genericError;
    const msg = (error as AxiosError<ApiErrorBody>).response?.data?.error?.message;
    // Backend messages are English except the AI ones; show them only when Hebrew.
    if (msg && /[\u0590-\u05ff]/.test(msg)) return msg;
  }
  return he.common.genericError;
}
