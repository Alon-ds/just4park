import type {
  ListingCalendar,
  Slot,
  SlotRangeBooking,
  Appeal,
  AppealFieldsUpdate,
  AppealsMeta,
  AppealSummary,
  AutofillPackage,
  AssistantResponse,
  AvailabilityWindowCreate,
  Booking,
  CvRun,
  CvVideo,
  GateCount,
  GateLineDraft,
  Lot,
  Listing,
  ListingImage,
  ListingHostDetails,
  ListingCreate,
  ListingSearchItem,
  ListingState,
  LotSearchResult,
  Quote,
  Routine,
  RoutineCreate,
  SavedLocation,
  SavedLotOut,
  SavedLocationCreate,
  SearchRequestV2,
  SpotLot,
  TokenResponse,
  User,
  VehicleType,
} from "../types";
import { API, http } from "./client";
import type { PriceQuote, PriceQuoteRequest } from "../lib/pricing-contract";
import { normalizeSearchResponseV2 } from "../lib/search-v2";

export interface SearchParams {
  lat: number;
  lon: number;
  radius_m: number;
  /** Arrival time (UTC ISO); more than 30 min ahead switches lots to the forecast. */
  at?: string;
  vehicle_type?: VehicleType;
}

export type {
  AvailabilityEvidence,
  CoordV2,
  JourneyLeg,
  PriceEstimate,
  RankingExplanation,
  RecommendedLot,
  SearchRequestV2,
  SearchResponseV2,
} from "../types";

export const usersApi = {
  devLogin: (email: string, roles: string[]) =>
    http.post<TokenResponse>(`${API.users}/auth/dev-login`, { email, roles }).then((r) => r.data),
  googleCallback: (code: string, state: string) =>
    http
      .get<TokenResponse>(`${API.users}/auth/google/callback`, {
        params: { code, state },
        withCredentials: true,
      })
      .then((r) => r.data),
  me: () => http.get<User>(`${API.users}/auth/me`).then((r) => r.data),
  becomeHost: () => http.post<User>(`${API.users}/auth/me/become-host`).then((r) => r.data),
};

export const routinesApi = {
  list: () => http.get<Routine[]>(`${API.users}/v1/routines`).then((r) => r.data),
  create: (body: RoutineCreate) =>
    http.post<Routine>(`${API.users}/v1/routines`, body).then((r) => r.data),
  update: (id: string, body: RoutineCreate) =>
    http.put<Routine>(`${API.users}/v1/routines/${id}`, body).then((r) => r.data),
  remove: (id: string) => http.delete(`${API.users}/v1/routines/${id}`).then(() => undefined),
};

export const savedLocationsApi = {
  list: () => http.get<SavedLocation[]>(`${API.users}/v1/saved-locations`).then((r) => r.data),
  create: (body: SavedLocationCreate) =>
    http.post<SavedLocation>(`${API.users}/v1/saved-locations`, body).then((r) => r.data),
  update: (id: string, body: SavedLocationCreate) =>
    http.put<SavedLocation>(`${API.users}/v1/saved-locations/${id}`, body).then((r) => r.data),
  remove: (id: string) =>
    http.delete(`${API.users}/v1/saved-locations/${id}`).then(() => undefined),
};

export const savedLotsApi = {
  list: () => http.get<SavedLotOut[]>(`${API.users}/v1/saved-lots`).then((r) => r.data),
  /** Idempotent on the server. */
  save: (lotId: string) =>
    http.put<SavedLotOut>(`${API.users}/v1/saved-lots/${encodeURIComponent(lotId)}`).then((r) => r.data),
  /** Idempotent on the server: removing a lot that is not saved is not an error. */
  remove: (lotId: string) =>
    http.delete(`${API.users}/v1/saved-lots/${encodeURIComponent(lotId)}`).then(() => undefined),
};

export const lotsApi = {
  drivingEta: (
    origin: { lat: number; lon: number },
    destination: { lat: number; lon: number },
    departure_at?: string,
    signal?: AbortSignal,
  ) =>
    http.post<{ departure_at?: string; arrival_at: string; duration_seconds: number; source?: string; computed_at?: string; traffic_data_available?: boolean }>(`${API.lots}/v1/navigation/driving-eta`, {
      origin,
      destination,
      departure_at,
    }, { signal }).then((r) => r.data),
  search: (p: SearchParams) =>
    http.get<LotSearchResult>(`${API.lots}/v1/lots/search`, { params: p }).then((r) => r.data),
  searchV2: (body: SearchRequestV2) =>
    http.post<unknown>(`${API.lots}/v1/lots/search/v2`, body)
      .then((r) => normalizeSearchResponseV2(r.data)),
  get: (id: string) =>
    http.get<Lot>(`${API.lots}/v1/lots/${encodeURIComponent(id)}`).then((r) => r.data),
  quote: (body: PriceQuoteRequest) =>
    http.post<PriceQuote>(`${API.lots}/v1/pricing/quote`, body).then((r) => r.data),
  configureGate: (id: string, body: { capacity: number; occupied: number; cv_enabled?: boolean }) =>
    http
      .put<GateCount>(`${API.lots}/v1/lots/${encodeURIComponent(id)}/gate`, body)
      .then((r) => r.data),
};

export interface StartRunBody {
  video_id: string;
  lot_id: string;
  line: GateLineDraft;
  realtime?: boolean;
}

export const cvApi = {
  listVideos: () => http.get<CvVideo[]>(`${API.cv}/v1/cv/videos`).then((r) => r.data),
  uploadVideo: (file: File, onProgress?: (fraction: number) => void) => {
    const form = new FormData();
    form.append("file", file);
    return http
      .post<CvVideo>(`${API.cv}/v1/cv/videos`, form, {
        onUploadProgress: (e) => onProgress?.(e.total ? e.loaded / e.total : 0),
      })
      .then((r) => r.data);
  },
  /** First frame (JPEG) of a video, to draw the gate line on. */
  preview: (id: string) =>
    http
      .get<Blob>(`${API.cv}/v1/cv/videos/${id}/preview`, { responseType: "blob" })
      .then((r) => r.data),
  startRun: (body: StartRunBody) =>
    http.post<CvRun>(`${API.cv}/v1/cv/runs`, body).then((r) => r.data),
  getRun: (id: string) => http.get<CvRun>(`${API.cv}/v1/cv/runs/${id}`).then((r) => r.data),
  /** Latest annotated frame, or null before the first one. */
  runFrame: (id: string) =>
    http
      .get<Blob>(`${API.cv}/v1/cv/runs/${id}/frame`, { responseType: "blob" })
      .then((r) => (r.status === 204 ? null : r.data)),
  stopRun: (id: string) =>
    http.post<CvRun>(`${API.cv}/v1/cv/runs/${id}/stop`).then((r) => r.data),
};

export const marketplaceApi = {
  searchListings: (p: SearchParams & { start_at: string; end_at: string; max_price?: number; vehicle_type?: VehicleType }) =>
    http
      .get<ListingSearchItem[]>(`${API.marketplace}/v1/listings/search`, { params: p })
      .then((r) => r.data),
  myListings: () =>
    http.get<Listing[]>(`${API.marketplace}/v1/listings/mine`).then((r) => r.data),
  demoInventory: () =>
    http.get<Listing[]>(`${API.marketplace}/v1/listings/demo-inventory`).then((r) => r.data),
  createListing: (body: ListingCreate) =>
    http.post<Listing>(`${API.marketplace}/v1/listings/drafts`, body).then((r) => r.data),
  setListingState: (id: string, state: ListingState) =>
    http.put<Listing>(`${API.marketplace}/v1/listings/${id}`, { state }).then((r) => r.data),
  createQuote: (listing_id: string, start_at: string, end_at: string) =>
    http
      .post<Quote>(`${API.marketplace}/v1/quotes`, { listing_id, start_at, end_at })
      .then((r) => r.data),
  listingCalendar: (id: string, from: string, to: string) =>
    http
      .get<ListingCalendar>(`${API.marketplace}/v1/listings/${id}/calendar`, { params: { from, to } })
      .then((r) => r.data),
  bookSlotRange: (body: { listing_id: string; slot: Slot; start_date: string; end_date: string; idempotency_key: string }) =>
    http.post<SlotRangeBooking>(`${API.marketplace}/v1/bookings/slot-range`, body).then((r) => r.data),
  listingImages: (id: string) =>
    http.get<ListingImage[]>(`${API.marketplace}/v1/listings/${id}/images`).then((r) => r.data),
  uploadListingImage: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return http.post<ListingImage>(`${API.marketplace}/v1/listings/${id}/images`, form).then((r) => r.data);
  },
  setCoverImage: (listingId: string, imageId: string) =>
    http.put<ListingImage>(`${API.marketplace}/v1/listings/${listingId}/images/${imageId}/cover`).then((r) => r.data),
  reorderListingImages: (listingId: string, image_ids: string[]) =>
    http.put<ListingImage[]>(`${API.marketplace}/v1/listings/${listingId}/images/order`, { image_ids }).then((r) => r.data),
  removeListingImage: (listingId: string, imageId: string) =>
    http.delete(`${API.marketplace}/v1/listings/${listingId}/images/${imageId}`).then(() => undefined),
  getListing: (id: string) => http.get<Listing>(`${API.marketplace}/v1/listings/${id}`).then((r) => r.data),
  hostListingDetails: (id: string) => http.get<ListingHostDetails>(`${API.marketplace}/v1/listings/${id}/host-details`).then((r) => r.data),
  updateListing: (id: string, body: Record<string, unknown>) =>
    http.put<Listing>(`${API.marketplace}/v1/listings/${id}`, body).then((r) => r.data),
  getQuote: (id: string) =>
    http.get<Quote>(`${API.marketplace}/v1/quotes/${id}`).then((r) => r.data),
  confirmBooking: (quote_id: string, idempotency_key: string) =>
    http
      .post<Booking>(`${API.marketplace}/v1/bookings`, { quote_id, idempotency_key })
      .then((r) => r.data),
  myBookings: () =>
    http.get<Booking[]>(`${API.marketplace}/v1/bookings/mine`).then((r) => r.data),
  listingBookings: (listingId: string) =>
    http
      .get<Booking[]>(`${API.marketplace}/v1/listings/${listingId}/bookings`)
      .then((r) => r.data),
  cancelBooking: (id: string) =>
    http.post<Booking>(`${API.marketplace}/v1/bookings/${id}/cancel`).then((r) => r.data),
  updateListingWindows: (id: string, windows: AvailabilityWindowCreate[]) =>
    http.put<Listing>(`${API.marketplace}/v1/listings/${id}`, { availability_windows: windows }).then((r) => r.data),
  requestBooking: (quote_id: string, idempotency_key: string) =>
    http
      .post<Booking>(`${API.marketplace}/v1/bookings/requests`, { quote_id, idempotency_key })
      .then((r) => r.data),
  approveBooking: (id: string) =>
    http.post<Booking>(`${API.marketplace}/v1/bookings/${id}/approve`).then((r) => r.data),
  declineBooking: (id: string) =>
    http.post<Booking>(`${API.marketplace}/v1/bookings/${id}/decline`).then((r) => r.data),
};

export const assistantApi = {
  query: (message: string, conversation_id: string | null) =>
    http
      .post<AssistantResponse>(`${API.assistant}/v1/assistant/query`, {
        message,
        conversation_id,
      })
      .then((r) => r.data),
};

export interface VoiceTranscription {
  request_id: string;
  transcript: string;
  language: string;
}

export interface VoiceInterpretation {
  request_id: string;
  intent: "search_parking" | "refine_search" | "select_result" | "read_results" | "navigate" | "unsupported";
  confidence: "high" | "medium" | "low";
  destination_text: string | null;
  start_at: string | null;
  duration_minutes: number | null;
  max_price_per_hour: number | null;
  filters: Array<"covered" | "private" | "ev" | "accessible">;
  follow_up: "cheaper" | "closer" | "next" | "previous" | "select_first" | "repeat" | null;
  needs_confirmation: boolean;
  reason: "blocked_action" | "invalid_model_output" | "model_unavailable" | "empty_transcript" | null;
}

export interface VoiceResolution {
  status: "resolved" | "ambiguous" | "not_found" | "out_of_area";
  label: string | null;
  latitude: number | null;
  longitude: number | null;
  source: "landmark" | "geocoded" | "snapped" | null;
  spoken_as: string | null;
  distance_to_landmark_m: number | null;
  confidence: "high" | "medium" | "low";
  /** True only when a city was named and the place is in another one. Anything else is used without asking. */
  confirm_recommended: boolean;
  /** Other places of the same name; the chosen one is not repeated. */
  candidates: { label: string; latitude: number; longitude: number }[];
  request_id: string;
}

export const voiceApi = {
  /** `near` is the driver's position. It only chooses between places of the same name. */
  resolve: (text: string, signal?: AbortSignal, near?: { lat: number; lon: number }) =>
    http
      .post<VoiceResolution>(`${API.assistant}/v1/voice/resolve-destination`, { text, near }, { timeout: 20_000, signal })
      .then((r) => r.data),
  interpret: (transcript: string, ctx: { hasResults: boolean; resultCount: number; language?: "he" | "en" }, signal?: AbortSignal) =>
    http
      .post<VoiceInterpretation>(
        `${API.assistant}/v1/voice/interpret`,
        { transcript, has_results: ctx.hasResults, result_count: ctx.resultCount, language: ctx.language ?? "he" },
        { timeout: 20_000, signal },
      )
      .then((r) => r.data),
  transcribe: (audio: Blob, language = "he-IL", signal?: AbortSignal) => {
    const body = new FormData();
    body.append("audio", audio, "voice.webm");
    body.append("language", language);
    return http
      .post<VoiceTranscription>(`${API.assistant}/v1/voice/transcriptions`, body, { timeout: 30_000, signal })
      .then((r) => r.data);
  },
};

const appealsBase = `${API.appeals}/v1/appeals`;

export const appealsApi = {
  meta: () => http.get<AppealsMeta>(`${appealsBase}/meta`).then((r) => r.data),
  list: () => http.get<AppealSummary[]>(appealsBase).then((r) => r.data),
  get: (id: string) => http.get<Appeal>(`${appealsBase}/${id}`).then((r) => r.data),
  upload: (file: File, onProgress?: (pct: number) => void) => {
    const form = new FormData();
    form.append("file", file);
    return http.post<Appeal>(appealsBase, form, {
      onUploadProgress: onProgress
        ? (e) => { if (e.total) onProgress(Math.round((e.loaded / e.total) * 100)); }
        : undefined,
    }).then((r) => r.data);
  },
  retryExtraction: (id: string) =>
    http.post<Appeal>(`${appealsBase}/${id}/extract`).then((r) => r.data),
  updateFields: (id: string, body: AppealFieldsUpdate) =>
    http.put<Appeal>(`${appealsBase}/${id}/fields`, body).then((r) => r.data),
  updateAnswers: (id: string, body: { ground?: string; grounds?: string[]; facts: string; evidence: string; responses?: Record<string, string> }) =>
    http.put<Appeal>(`${appealsBase}/${id}/answers`, body).then((r) => r.data),
  uploadEvidence: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return http.post(`${appealsBase}/${id}/evidence`, form).then((r) => r.data);
  },
  getEvidence: (id: string, documentId: string) =>
    http.get<Blob>(`${appealsBase}/${id}/evidence/${documentId}`, { responseType: "blob" }).then((r) => r.data),
  deleteEvidence: (id: string, documentId: string) =>
    http.delete(`${appealsBase}/${id}/evidence/${documentId}`).then((r) => r.data),
  createDraft: (id: string, provider: "deterministic" | "bedrock" = "deterministic") => http.post<Appeal>(`${appealsBase}/${id}/drafts`, { provider }).then((r) => r.data),
  editDraft: (id: string, body: string) =>
    http.put<Appeal>(`${appealsBase}/${id}/drafts/current`, { body }).then((r) => r.data),
  reviseDraft: (id: string, action: "improve" | "formal" | "strengthen" | "shorten", draft_id: string, text_hash: string) =>
    http.post<Appeal>(`${appealsBase}/${id}/drafts/revise`, { action, draft_id, text_hash }).then((r) => r.data),
  approve: (id: string, draft_id: string, text_hash: string) =>
    http.post<Appeal>(`${appealsBase}/${id}/approve`, { draft_id, text_hash }).then((r) => r.data),
  autofill: (
    id: string,
    body: {
      text_hash: string;
      target: "demo" | "authority";
      confirm: boolean;
      full_name?: string;
      id_number?: string;
    },
  ) => http.post<AutofillPackage>(`${appealsBase}/${id}/autofill`, body).then((r) => r.data),
  markSubmitted: (id: string, confirmation_number: string, idempotency_key: string) =>
    http
      .post<Appeal>(`${appealsBase}/${id}/mark-submitted`, {
        confirmation_number,
        idempotency_key,
        confirm: true,
      })
      .then((r) => r.data),
  cancel: (id: string) => http.post<Appeal>(`${appealsBase}/${id}/cancel`).then((r) => r.data),
  document: (id: string) =>
    http.get<Blob>(`${appealsBase}/${id}/document`, { responseType: "blob" }).then((r) => r.data),
  deleteDocument: (id: string) =>
    http.delete(`${appealsBase}/${id}/document`).then(() => undefined),
};

export const spotsApi = {
  listLots: () => http.get<SpotLot[]>(`${API.cv}/v1/cv/spots/lots`).then((r) => r.data),
  /** Latest frame with free (green) and occupied (red) spots drawn on it. */
  /** Short-lived token for the MJPEG <img> stream (an <img> cannot send the auth header). */
  streamToken: (key: string) =>
    http
      .post<{ token: string; expires_in_s: number }>(`${API.cv}/v1/cv/spots/lots/${encodeURIComponent(key)}/stream-token`)
      .then((r) => r.data),
  frame: (key: string) =>
    http
      .get<Blob>(`${API.cv}/v1/cv/spots/lots/${encodeURIComponent(key)}/frame`, { responseType: "blob" })
      .then((r) => r.data),
};
