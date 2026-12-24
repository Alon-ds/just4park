/**
 * API client — talks to the existing just4park backend.
 * Base URL from app.config.ts extra.apiBaseUrl, overridable via env.
 */
import Constants from "expo-constants";
import * as SecureStore from "expo-secure-store";

// In development the app talks to the same host:port it loaded its JS from (Metro forwards /api, see
// metro.config.js), so a changed Mac IP or proxy port needs no config edit. Production builds use extra.apiBaseUrl.
const devHost: string | undefined = __DEV__ ? (Constants.expoConfig as any)?.hostUri : undefined;
const BASE_URL: string = devHost
  ? `http://${devHost}`
  : ((Constants.expoConfig?.extra as any)?.apiBaseUrl ?? (__DEV__ ? "http://10.100.102.14:5199" : ""));

/** Dev only: the backend serves /auth/dev-login only when ENV=dev. Never read outside __DEV__; app.config.ts omits it for non-development profiles. */
const DEV_LOGIN_EMAIL: string | undefined = !__DEV__ ? undefined : (Constants.expoConfig?.extra as any)?.devLoginEmail;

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

let devLoginInFlight: Promise<string | null> | null = null;

async function ensureToken(): Promise<string | null> {
  const existing = await getToken();
  if (existing || !DEV_LOGIN_EMAIL) return existing;
  devLoginInFlight ??= (async () => {
    try {
      const res = await fetch(`${BASE_URL}/api/users/auth/dev-login`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ email: DEV_LOGIN_EMAIL, roles: ["driver"] }),
      });
      if (!res.ok) return null;
      const { access_token } = (await res.json()) as { access_token: string };
      await setToken(access_token);
      return access_token;
    } catch {
      return null;
    } finally {
      devLoginInFlight = null;
    }
  })();
  return devLoginInFlight;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await ensureToken();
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
  parkingKind?: "public" | "private";
};

/** Subset of public-lots-service SearchResponseV2 that the app reads. */
type RawLeg = { duration_seconds?: number | null; distance_meters?: number | null };
type RawRecommendation = {
  lot_id: string;
  name: string;
  address: string | null;
  lat: number;
  lon: number;
  distance_m: number;
  walking?: RawLeg;
  driving?: RawLeg;
  price?: { total_agorot: number | null; status: "exact" | "estimated" | "unavailable" };
  availability?: { tier?: string };
};

const KNOWN_STATUS = new Set(["AVAILABLE", "LIMITED", "ALMOST_FULL", "FULL", "UNKNOWN", "CLOSED"]);
const lotCache = new Map<string, Lot>(); // the detail screen shows what search already returned

function toLot(r: RawRecommendation, kind: "public" | "private"): Lot {
  const tier = r.availability?.tier ?? "UNKNOWN";
  const minutes = (leg?: RawLeg) => (leg?.duration_seconds != null ? Math.round(leg.duration_seconds / 60) : null);
  return {
    id: r.lot_id,
    name: r.name,
    address: r.address ?? undefined,
    lat: r.lat,
    lng: r.lon,
    status: (KNOWN_STATUS.has(tier) ? tier : "UNKNOWN") as Lot["status"],
    price: r.price?.total_agorot != null
      ? { total: r.price.total_agorot / 100, currency: "ILS", isEstimated: r.price.status !== "exact" }
      : null,
    driveMinutes: minutes(r.driving),
    walkMinutes: minutes(r.walking),
    walkDistanceM: r.walking?.distance_meters ?? r.distance_m,
    isPrivate: kind === "private",
  };
}

export const lots = {
  search: async (q: SearchQuery) => {
    const kind = q.parkingKind ?? "public";
    const raw = await api.post<{ recommendations: RawRecommendation[] }>("/api/lots/v1/lots/search/v2", {
      destination: { lat: q.destination.lat, lon: q.destination.lng },
      origin: q.origin ? { lat: q.origin.lat, lon: q.origin.lng } : undefined,
      departure_at: q.departAt ?? undefined,
      duration_minutes: q.durationMinutes,
      radius_m: q.radiusMeters,
      include_unknown_price_alternatives: false,
      parking_kind: kind,
      routing_enabled: !!q.origin,
    });
    const results = raw.recommendations.map((r) => toLot(r, kind));
    results.forEach((l) => lotCache.set(l.id, l));
    return { results };
  },
  byId: async (id: string): Promise<Lot> => {
    const hit = lotCache.get(id);
    if (!hit) throw { status: 404, message: "lot not in cache" } as ApiError;
    return hit;
  },
};

export const auth = {
  me: () => api.get<{ email: string; roles: string[] }>("/api/users/auth/me"),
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
