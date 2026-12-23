/**
 * API client — talks to the existing just4park backend.
 * Base URL from app.json extra.apiBaseUrl, overridable via env.
 */
import Constants from "expo-constants";
import * as SecureStore from "expo-secure-store";

const BASE_URL: string =
  (Constants.expoConfig?.extra as any)?.apiBaseUrl ?? "http://10.100.102.14:5443";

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

export type ApiError = { status: number; message: string; body?: unknown };

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await getToken();
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (init.body && !(init.body instanceof FormData) && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${BASE_URL}${path}`, { ...init, headers });
  const ctype = res.headers.get("content-type") ?? "";
  const payload = ctype.includes("application/json") ? await res.json().catch(() => null) : await res.text();

  if (!res.ok) {
    const err: ApiError = {
      status: res.status,
      message: (payload && typeof payload === "object" && (payload as any).message) || `HTTP ${res.status}`,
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
  postForm: <T>(path: string, body: FormData) => request<T>(path, { method: "POST", body }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: body != null ? JSON.stringify(body) : undefined }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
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

/* ------------------------------------------------------------------
 * Voice — ai-service (/api/assistant). Mirrors frontend/src/api/services.ts.
 * The server only returns a closed-schema instruction; it never books, pays or cancels.
 * ------------------------------------------------------------------ */

export type VoiceInterpretation = {
  request_id: string;
  intent: "search_parking" | "refine_search" | "select_result" | "read_results" | "navigate" | "unsupported";
  confidence: "high" | "medium" | "low";
  destination_text: string | null;
  start_at: string | null;
  duration_minutes: number | null;
  max_price_per_hour: number | null;
  filters: ("covered" | "private" | "ev" | "accessible")[];
  follow_up: "cheaper" | "closer" | "next" | "previous" | "select_first" | "repeat" | null;
  needs_confirmation: boolean;
  reason: "blocked_action" | "invalid_model_output" | "model_unavailable" | "empty_transcript" | null;
};

export const voice = {
  /** `audioUri` is a local m4a file produced by expo-av. Audio is never stored on the server. */
  transcribe: (audioUri: string, language: "he-IL" | "en-US" = "he-IL") => {
    const body = new FormData();
    body.append("audio", { uri: audioUri, name: "voice.m4a", type: "audio/mp4" } as any);
    body.append("language", language);
    return api.postForm<{ request_id: string; transcript: string; language: string }>(
      "/api/assistant/v1/voice/transcriptions",
      body,
    );
  },
  interpret: (transcript: string, ctx: { hasResults: boolean; resultCount: number }) =>
    api.post<VoiceInterpretation>("/api/assistant/v1/voice/interpret", {
      transcript,
      has_results: ctx.hasResults,
      result_count: ctx.resultCount,
      language: "he",
    }),
};
