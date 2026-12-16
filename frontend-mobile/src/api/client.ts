/**
 * API client — talks to the existing just4park backend.
 * Base URL from app.json extra.apiBaseUrl, overridable via env.
 */
import Constants from "expo-constants";
import * as SecureStore from "expo-secure-store";
import { resolveBaseUrl } from "@/lib/baseUrl";

const DEV_FALLBACK_URL = "http://10.100.102.14:5443";

/** Checked on every request: release builds refuse a non-https address instead of sending tokens in clear. */
function baseUrl(): string {
  const configured =
    process.env.EXPO_PUBLIC_API_BASE_URL ||
    (Constants.expoConfig?.extra as any)?.apiBaseUrl ||
    DEV_FALLBACK_URL;
  return resolveBaseUrl(configured, __DEV__);
}

const TOKEN_KEY = "just4park.token";

async function getToken(): Promise<string | null> {
  try {
    return await SecureStore.getItemAsync(TOKEN_KEY);
  } catch {
    return null;
  }
}

export async function setToken(value: string | null): Promise<void> {
  if (value == null) await SecureStore.deleteItemAsync(TOKEN_KEY);
  else await SecureStore.setItemAsync(TOKEN_KEY, value);
}

export type ApiError = { status: number; message: string; code?: string; body?: unknown };

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await getToken();
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  // A FormData body needs fetch to set its own multipart boundary.
  if (init.body && !(init.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${baseUrl()}${path}`, { ...init, headers });
  const ctype = res.headers.get("content-type") ?? "";
  const payload = ctype.includes("application/json") ? await res.json().catch(() => null) : await res.text();

  if (!res.ok) {
    const nested = payload && typeof payload === "object" ? (payload as any).error : undefined;
    const err: ApiError = {
      status: res.status,
      message:
        (payload && typeof payload === "object" && (payload as any).message) || nested?.message || `HTTP ${res.status}`,
      code: typeof nested?.code === "string" ? nested.code : undefined,
      body: payload,
    };
    throw err;
  }
  return payload as T;
}

export const api = {
  get: <T>(path: string) => request<T>(path, { method: "GET" }),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body != null ? JSON.stringify(body) : undefined }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: body != null ? JSON.stringify(body) : undefined }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
  /** Multipart upload with a hard timeout so a bad connection ends in an error, not a spinner. */
  postForm: async <T>(path: string, form: FormData, timeoutMs = 20_000): Promise<T> => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await request<T>(path, { method: "POST", body: form, signal: controller.signal });
    } finally {
      clearTimeout(timer);
    }
  },
};

/* ------------------------------------------------------------------
 * Domain types & endpoints — mirror the existing backend contracts.
 * ------------------------------------------------------------------ */

export type LatLng = { lat: number; lng: number };

export type Lot = {
  id: string;
  name: string;
  address?: string;
  lat: number;
  lng: number;
  status: "AVAILABLE" | "LIMITED" | "ALMOST_FULL" | "FULL" | "UNKNOWN" | "CLOSED";
  availableNow?: number | null;
  capacity?: number | null;
  predicted?: { atArrival?: number; confidence?: "low" | "medium" | "high" } | null;
  price?: { total?: number; currency?: string; isEstimated?: boolean } | null;
  driveMinutes?: number | null;
  walkMinutes?: number | null;
  walkDistanceM?: number | null;
  tariff?: { label: string; value: string }[] | null;
  isPrivate?: boolean;
};

export type SearchQuery = {
  destination: LatLng;
  origin?: LatLng | null;
  departAt?: string | null; // ISO
  durationMinutes: number;
  radiusMeters?: number;
};

export const lots = {
  search: (q: SearchQuery) => api.post<{ results: Lot[] }>("/api/search", q),
  byId: (id: string) => api.get<Lot>(`/api/lots/${id}`),
};

export const auth = {
  requestCode: (email: string) => api.post<{ ok: true }>("/api/auth/request", { email }),
  verify: (email: string, code: string) =>
    api.post<{ token: string }>("/api/auth/verify", { email, code }),
  me: () => api.get<{ email: string; roles: string[] }>("/api/me"),
};

export const bookings = {
  list: () => api.get<{ bookings: unknown[] }>("/api/bookings"),
};

export const appeals = {
  list: () => api.get<{ appeals: unknown[] }>("/api/appeals"),
  extract: (imageUri: string) => api.post<{ fields: Record<string, string> }>("/api/appeals/extract", { imageUri }),
};

export type VoiceTranscription = { transcript: string; language: string; duration_ms: number | null };

export const voice = {
  transcribe: (recording: { uri: string; mimeType: string; durationMs: number }) => {
    const form = new FormData();
    // React Native uploads a file from its local uri; the cast is the documented FormData shape.
    form.append("audio", { uri: recording.uri, name: "voice.m4a", type: recording.mimeType } as unknown as Blob);
    form.append("language", "he-IL");
    form.append("duration_ms", String(Math.round(recording.durationMs)));
    return api.postForm<VoiceTranscription>("/api/assistant/v1/voice/transcribe", form);
  },
};
