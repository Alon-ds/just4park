import axios, { AxiosError } from "axios";
import { errorCodes, he } from "../i18n/he";
import type { ApiErrorBody } from "../types";

// Public API prefixes. The Vite dev proxy and the production nginx both map
// each prefix to its service and strip it.
export const API = {
  users: "/api/users",
  lots: "/api/lots",
  marketplace: "/api/marketplace",
  assistant: "/api/assistant",
  appeals: "/api/appeals",
  cv: "/api/cv",
} as const;

export const TOKEN_KEY = "j4p_token";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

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

export const http = axios.create();

/** Reads give up after this long so an unreachable backend ends in an error, not an endless spinner. */
export const READ_TIMEOUT_MS = 20_000;

http.interceptors.request.use((config) => {
  // Only GETs: uploads and long-running actions (AI extraction, bookings) keep no limit.
  if ((config.method ?? "get").toLowerCase() === "get" && !config.timeout) config.timeout = READ_TIMEOUT_MS;
  const token = getToken();
  if (token) config.headers.set("Authorization", `Bearer ${token}`);
  return config;
});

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

export function errorCode(error: unknown): string | null {
  if (!axios.isAxiosError(error)) return null;
  return (error as AxiosError<ApiErrorBody>).response?.data?.error?.code ?? null;
}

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
