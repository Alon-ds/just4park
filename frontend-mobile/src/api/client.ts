/**
 * API client for the real just4park backend. Paths use the same prefixes as the web app
 * (`/api/users`, `/api/lots`, `/api/assistant`), which the dev server and nginx route to each service.
 * Base URL: see baseUrl() below.
 */
import Constants from "expo-constants";
import * as SecureStore from "expo-secure-store";
import { resolveBaseUrl } from "@/lib/baseUrl";
import {
  appealsFromResponse,
  bookingsFromResponse,
  buildSearchRequest,
  lotOutToLot,
  savedLotsFromResponse,
  savedPlaceFromResponse,
  savedPlacesFromResponse,
  searchResponseToLots,
} from "./adapters";
import type { ApiError, AppealSummary, AuthUser, Booking, Lot, SavedLot, SavedPlace, SearchQuery } from "./types";
import { placeBody, type PlaceInput } from "@/places/savedPlaces";

export type { ApiError, AppealSummary, AuthUser, Booking, LatLng, Lot, SavedLot, SavedPlace, SearchQuery } from "./types";

const DEV_FALLBACK_URL = "http://10.100.102.14:5199";

/**
 * Checked on every request. EXPO_PUBLIC_API_BASE_URL wins; in development the app otherwise talks to the host it
 * loaded its JS from (Metro forwards /api, see metro.config.js); builds use extra.apiBaseUrl from app.config.ts.
 * Release builds refuse a non-https address instead of sending tokens in clear.
 */
function baseUrl(): string {
  const devHost: string | undefined = __DEV__ ? (Constants.expoConfig as any)?.hostUri : undefined;
  const configured =
    process.env.EXPO_PUBLIC_API_BASE_URL ||
    (devHost ? `http://${devHost}` : undefined) ||
    (Constants.expoConfig?.extra as any)?.apiBaseUrl ||
    (__DEV__ ? DEV_FALLBACK_URL : "");
  return resolveBaseUrl(configured, __DEV__);
}

const TOKEN_KEY = "just4park.token";

export async function getToken(): Promise<string | null> {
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

let onUnauthorized: (() => void) | null = null;
/** The auth provider registers its sign-out here so an expired or rejected token ends the session. */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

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
    if (res.status === 401 && token) onUnauthorized?.();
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
 * Endpoints — mirror the real backend contracts (see the web app's api/services.ts).
 * ------------------------------------------------------------------ */

export const lots = {
  search: async (q: SearchQuery): Promise<{ results: Lot[] }> => {
    const raw = await api.post<unknown>("/api/lots/v1/lots/search/v2", buildSearchRequest(q));
    return { results: searchResponseToLots(raw) };
  },
  byId: async (id: string): Promise<Lot> =>
    lotOutToLot(await api.get<unknown>(`/api/lots/v1/lots/${encodeURIComponent(id)}`)),
};

export const auth = {
  /** Only works when the backend runs with ENV=dev; real servers answer 404. */
  devLogin: (email: string) =>
    api.post<{ access_token: string }>("/api/users/auth/dev-login", { email, roles: ["driver"] }),
  /** Exchanges a Google ID token (and the nonce used for the request) for an app token. */
  googleIdToken: (idToken: string, nonce: string) =>
    api.post<{ access_token: string }>("/api/users/auth/google/id-token", { id_token: idToken, nonce }),
  me: () => api.get<AuthUser>("/api/users/auth/me"),
};

export const bookings = {
  /** The signed-in driver's bookings, newest data first from the server. Read-only on mobile. */
  mine: async (): Promise<Booking[]> =>
    bookingsFromResponse(await api.get<unknown>("/api/marketplace/v1/bookings/mine")),
};

const SAVED_LOTS_PATH = "/api/users/v1/saved-lots";

export const savedLots = {
  list: async (): Promise<SavedLot[]> => savedLotsFromResponse(await api.get<unknown>(SAVED_LOTS_PATH)),
  /** Idempotent on the server. */
  save: (lotId: string) => api.put<unknown>(`${SAVED_LOTS_PATH}/${encodeURIComponent(lotId)}`),
  /** Idempotent on the server: removing a lot that is not saved is not an error. */
  remove: (lotId: string) => api.del<unknown>(`${SAVED_LOTS_PATH}/${encodeURIComponent(lotId)}`),
};

const SAVED_PLACES_PATH = "/api/users/v1/saved-locations";

export const savedPlaces = {
  list: async (): Promise<SavedPlace[]> => savedPlacesFromResponse(await api.get<unknown>(SAVED_PLACES_PATH)),
  /** Writing an occupied home or work slot replaces that place in place (the server keeps its id). */
  create: async (input: PlaceInput): Promise<SavedPlace> => {
    const place = savedPlaceFromResponse(await api.post<unknown>(SAVED_PLACES_PATH, placeBody(input)));
    if (!place) throw new Error("Unexpected saved place response");
    return place;
  },
  /** Changes name, address and position of one place; its slot never changes. */
  update: async (id: string, input: PlaceInput): Promise<SavedPlace> => {
    const place = savedPlaceFromResponse(await api.put<unknown>(`${SAVED_PLACES_PATH}/${encodeURIComponent(id)}`, placeBody(input)));
    if (!place) throw new Error("Unexpected saved place response");
    return place;
  },
  remove: (id: string) => api.del<unknown>(`${SAVED_PLACES_PATH}/${encodeURIComponent(id)}`),
};

const APPEALS_PATH = "/api/appeals/v1/appeals";
const APPEAL_UPLOAD_TIMEOUT_MS = 60_000;

export const appeals = {
  list: async (): Promise<AppealSummary[]> => appealsFromResponse(await api.get<unknown>(APPEALS_PATH)),
  /** Stores a photographed ticket as a new appeal. Details are completed on the website. */
  upload: (file: { uri: string; name: string; type: string }) => {
    const form = new FormData();
    // React Native uploads a file from its local uri; the cast is the documented FormData shape.
    form.append("file", file as unknown as Blob);
    return api.postForm<{ id: string; status: string }>(APPEALS_PATH, form, APPEAL_UPLOAD_TIMEOUT_MS);
  },
};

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

export type VoiceResolution = {
  status: "resolved" | "ambiguous" | "not_found" | "out_of_area";
  label: string | null;
  latitude: number | null;
  longitude: number | null;
  source: "landmark" | "geocoded" | "snapped" | null;
  /** For snapped results: the words the user said. */
  spoken_as: string | null;
  distance_to_landmark_m: number | null;
  confidence: "high" | "medium" | "low";
  /** True only when a city was named and the place is in another one. Anything else is searched without asking. */
  confirm_recommended: boolean;
  /** Other places of the same name; the chosen one is not repeated. */
  candidates: { label: string; latitude: number; longitude: number }[];
  request_id?: string;
};

export const voice = {
  resolve: (text: string, near?: { lat: number; lon: number }) =>
    api.post<VoiceResolution>("/api/assistant/v1/voice/resolve-destination", { text, near }),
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
