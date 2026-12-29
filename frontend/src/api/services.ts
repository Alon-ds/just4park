/**
 * Just4Park API client layer.
 *
 * Every HTTP request from the React app to a backend service is defined here, grouped by
 * service: usersApi, routinesApi, savedLocationsApi, lotsApi, cvApi, marketplaceApi,
 * assistantApi, voiceApi, appealsApi and spotsApi.
 *
 * This file only sends requests and returns the responses. It runs no database query and no
 * model; the ranking, forecast and pricing are done by the backend.
 */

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

/** Query for the lot search: a point, a radius and optional arrival time and vehicle type. */
export interface SearchParams {
  /** Latitude of the search centre. */
  lat: number;
  /** Longitude of the search centre. */
  lon: number;
  /** Search radius in metres. */
  radius_m: number;
  /** Arrival time (UTC ISO); more than 30 min ahead switches lots to the forecast. */
  at?: string;
  /** Vehicle type, used for vehicle-specific pricing and fit. */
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

/** Accounts and sessions (user-service): login, current user, host role. */
export const usersApi = {
  /**
   * Dev-only login: returns a token for the given email and roles (rejected outside dev).
   * Calls `POST /auth/dev-login` on user-service.
   */
  devLogin: (email: string, roles: string[]) =>
    http.post<TokenResponse>(`${API.users}/auth/dev-login`, { email, roles }).then((r) => r.data),
  /**
   * Completes Google sign-in by exchanging the OAuth code and state for a token.
   * Calls `GET /auth/google/callback` on user-service.
   */
  googleCallback: (code: string, state: string) =>
    http
      .get<TokenResponse>(`${API.users}/auth/google/callback`, {
        params: { code, state },
        withCredentials: true,
      })
      .then((r) => r.data),
  /**
   * Returns the signed-in user.
   * Calls `GET /auth/me` on user-service.
   */
  me: () => http.get<User>(`${API.users}/auth/me`).then((r) => r.data),
  /**
   * Adds the host role to the signed-in user and returns the updated user.
   * Calls `POST /auth/me/become-host` on user-service.
   */
  becomeHost: () => http.post<User>(`${API.users}/auth/me/become-host`).then((r) => r.data),
};

/** Recurring parking routines of the signed-in user (user-service). */
export const routinesApi = {
  /**
   * Lists the user's saved parking routines.
   * Calls `GET /v1/routines` on user-service.
   */
  list: () => http.get<Routine[]>(`${API.users}/v1/routines`).then((r) => r.data),
  /**
   * Creates a routine.
   * Calls `POST /v1/routines` on user-service.
   */
  create: (body: RoutineCreate) =>
    http.post<Routine>(`${API.users}/v1/routines`, body).then((r) => r.data),
  /**
   * Replaces the routine with the given id.
   * Calls `PUT /v1/routines/{id}` on user-service.
   */
  update: (id: string, body: RoutineCreate) =>
    http.put<Routine>(`${API.users}/v1/routines/${id}`, body).then((r) => r.data),
  /**
   * Deletes the routine with the given id.
   * Calls `DELETE /v1/routines/{id}` on user-service.
   */
  remove: (id: string) => http.delete(`${API.users}/v1/routines/${id}`).then(() => undefined),
};

/** Places the user saved, such as home or work (user-service). */
export const savedLocationsApi = {
  /**
   * Lists the user's saved locations (e.g. home, work).
   * Calls `GET /v1/saved-locations` on user-service.
   */
  list: () => http.get<SavedLocation[]>(`${API.users}/v1/saved-locations`).then((r) => r.data),
  /**
   * Saves a new location.
   * Calls `POST /v1/saved-locations` on user-service.
   */
  create: (body: SavedLocationCreate) =>
    http.post<SavedLocation>(`${API.users}/v1/saved-locations`, body).then((r) => r.data),
  /**
   * Replaces the saved location with the given id.
   * Calls `PUT /v1/saved-locations/{id}` on user-service.
   */
  update: (id: string, body: SavedLocationCreate) =>
    http.put<SavedLocation>(`${API.users}/v1/saved-locations/${id}`, body).then((r) => r.data),
  /**
   * Deletes the saved location with the given id.
   * Calls `DELETE /v1/saved-locations/{id}` on user-service.
   */
  remove: (id: string) =>
    http.delete(`${API.users}/v1/saved-locations/${id}`).then(() => undefined),
};

/** Public parking lots: search, details, pricing, driving ETA and gate setup (public-lots-service). */
export const lotsApi = {
  /**
   * Estimated driving time and arrival between two points; `signal` lets the caller cancel the request.
   * Calls `POST /v1/navigation/driving-eta` on public-lots-service.
   */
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
  /**
   * Legacy lot search around a point and radius; after 30 min ahead it uses the forecast.
   * Calls `GET /v1/lots/search` on public-lots-service.
   */
  search: (p: SearchParams) =>
    http.get<LotSearchResult>(`${API.lots}/v1/lots/search`, { params: p }).then((r) => r.data),
  /**
   * Ranked lot search (v2) with price, walking and journey data; the response is normalized before use.
   * Calls `POST /v1/lots/search/v2` on public-lots-service.
   */
  searchV2: (body: SearchRequestV2) =>
    http.post<unknown>(`${API.lots}/v1/lots/search/v2`, body)
      .then((r) => normalizeSearchResponseV2(r.data)),
  /**
   * Returns one public lot by id.
   * Calls `GET /v1/lots/{id}` on public-lots-service.
   */
  get: (id: string) =>
    http.get<Lot>(`${API.lots}/v1/lots/${encodeURIComponent(id)}`).then((r) => r.data),
  /**
   * Price quote for parking at a lot for the requested time.
   * Calls `POST /v1/pricing/quote` on public-lots-service.
   */
  quote: (body: PriceQuoteRequest) =>
    http.post<PriceQuote>(`${API.lots}/v1/pricing/quote`, body).then((r) => r.data),
  /**
   * Sets a lot's gate-counter capacity and current occupancy, and optionally turns on camera counting.
   * Calls `PUT /v1/lots/{id}/gate` on public-lots-service.
   */
  configureGate: (id: string, body: { capacity: number; occupied: number; cv_enabled?: boolean }) =>
    http
      .put<GateCount>(`${API.lots}/v1/lots/${encodeURIComponent(id)}/gate`, body)
      .then((r) => r.data),
};

/** Request body to start a vehicle-counting run. */
export interface StartRunBody {
  /** Video to analyse. */
  video_id: string;
  /** Lot whose gate counter the run updates. */
  lot_id: string;
  /** Entry/exit line drawn on the video's first frame. */
  line: GateLineDraft;
  /** Play at real time instead of as fast as possible. */
  realtime?: boolean;
}

/** Gate-camera videos and vehicle-counting runs (cv-edge-service). */
export const cvApi = {
  /**
   * Lists the uploaded gate-camera videos.
   * Calls `GET /v1/cv/videos` on cv-edge-service.
   */
  listVideos: () => http.get<CvVideo[]>(`${API.cv}/v1/cv/videos`).then((r) => r.data),
  /**
   * Uploads a video; `onProgress` receives the upload fraction (0 to 1).
   * Calls `POST /v1/cv/videos` on cv-edge-service.
   */
  uploadVideo: (file: File, onProgress?: (fraction: number) => void) => {
    const form = new FormData();
    form.append("file", file);
    return http
      .post<CvVideo>(`${API.cv}/v1/cv/videos`, form, {
        onUploadProgress: (e) => onProgress?.(e.total ? e.loaded / e.total : 0),
      })
      .then((r) => r.data);
  },
  /**
   * First frame (JPEG) of a video, to draw the gate line on.
   * Calls `GET /v1/cv/videos/{id}/preview` on cv-edge-service.
   */
  preview: (id: string) =>
    http
      .get<Blob>(`${API.cv}/v1/cv/videos/${id}/preview`, { responseType: "blob" })
      .then((r) => r.data),
  /**
   * Starts counting vehicles on a video for a lot, using the drawn gate line.
   * Calls `POST /v1/cv/runs` on cv-edge-service.
   */
  startRun: (body: StartRunBody) =>
    http.post<CvRun>(`${API.cv}/v1/cv/runs`, body).then((r) => r.data),
  /**
   * Returns the status and counts of a counting run.
   * Calls `GET /v1/cv/runs/{id}` on cv-edge-service.
   */
  getRun: (id: string) => http.get<CvRun>(`${API.cv}/v1/cv/runs/${id}`).then((r) => r.data),
  /**
   * Latest annotated frame, or null before the first one.
   * Calls `GET /v1/cv/runs/{id}/frame` on cv-edge-service.
   */
  runFrame: (id: string) =>
    http
      .get<Blob>(`${API.cv}/v1/cv/runs/${id}/frame`, { responseType: "blob" })
      .then((r) => (r.status === 204 ? null : r.data)),
  /**
   * Stops a running count and returns its final state.
   * Calls `POST /v1/cv/runs/{id}/stop` on cv-edge-service.
   */
  stopRun: (id: string) =>
    http.post<CvRun>(`${API.cv}/v1/cv/runs/${id}/stop`).then((r) => r.data),
};

/** Private parking marketplace: listings, images, quotes and bookings (marketplace-service). */
export const marketplaceApi = {
  /**
   * Searches private listings near a point that are free between `start_at` and `end_at`.
   * Calls `GET /v1/listings/search` on marketplace-service.
   */
  searchListings: (p: SearchParams & { start_at: string; end_at: string; max_price?: number; vehicle_type?: VehicleType }) =>
    http
      .get<ListingSearchItem[]>(`${API.marketplace}/v1/listings/search`, { params: p })
      .then((r) => r.data),
  /**
   * Lists the host's own listings.
   * Calls `GET /v1/listings/mine` on marketplace-service.
   */
  myListings: () =>
    http.get<Listing[]>(`${API.marketplace}/v1/listings/mine`).then((r) => r.data),
  /**
   * Lists the demo listings (development inventory).
   * Calls `GET /v1/listings/demo-inventory` on marketplace-service.
   */
  demoInventory: () =>
    http.get<Listing[]>(`${API.marketplace}/v1/listings/demo-inventory`).then((r) => r.data),
  /**
   * Creates a draft listing.
   * Calls `POST /v1/listings/drafts` on marketplace-service.
   */
  createListing: (body: ListingCreate) =>
    http.post<Listing>(`${API.marketplace}/v1/listings/drafts`, body).then((r) => r.data),
  /**
   * Changes a listing's state (for example publish or pause).
   * Calls `PUT /v1/listings/{id}` on marketplace-service.
   */
  setListingState: (id: string, state: ListingState) =>
    http.put<Listing>(`${API.marketplace}/v1/listings/${id}`, { state }).then((r) => r.data),
  /**
   * Creates a price quote for a listing and time range.
   * Calls `POST /v1/quotes` on marketplace-service.
   */
  createQuote: (listing_id: string, start_at: string, end_at: string) =>
    http
      .post<Quote>(`${API.marketplace}/v1/quotes`, { listing_id, start_at, end_at })
      .then((r) => r.data),
  /**
   * Returns a listing's availability calendar for a date range.
   * Calls `GET /v1/listings/{id}/calendar` on marketplace-service.
   */
  listingCalendar: (id: string, from: string, to: string) =>
    http
      .get<ListingCalendar>(`${API.marketplace}/v1/listings/${id}/calendar`, { params: { from, to } })
      .then((r) => r.data),
  /**
   * Books a day slot over a date range; `idempotency_key` makes retries safe.
   * Calls `POST /v1/bookings/slot-range` on marketplace-service.
   */
  bookSlotRange: (body: { listing_id: string; slot: Slot; start_date: string; end_date: string; idempotency_key: string }) =>
    http.post<SlotRangeBooking>(`${API.marketplace}/v1/bookings/slot-range`, body).then((r) => r.data),
  /**
   * Lists a listing's images.
   * Calls `GET /v1/listings/{id}/images` on marketplace-service.
   */
  listingImages: (id: string) =>
    http.get<ListingImage[]>(`${API.marketplace}/v1/listings/${id}/images`).then((r) => r.data),
  /**
   * Uploads an image to a listing.
   * Calls `POST /v1/listings/{id}/images` on marketplace-service.
   */
  uploadListingImage: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return http.post<ListingImage>(`${API.marketplace}/v1/listings/${id}/images`, form).then((r) => r.data);
  },
  /**
   * Marks an image as the listing's cover.
   * Calls `PUT /v1/listings/{listingId}/images/{imageId}/cover` on marketplace-service.
   */
  setCoverImage: (listingId: string, imageId: string) =>
    http.put<ListingImage>(`${API.marketplace}/v1/listings/${listingId}/images/${imageId}/cover`).then((r) => r.data),
  /**
   * Sets the display order of a listing's images.
   * Calls `PUT /v1/listings/{listingId}/images/order` on marketplace-service.
   */
  reorderListingImages: (listingId: string, image_ids: string[]) =>
    http.put<ListingImage[]>(`${API.marketplace}/v1/listings/${listingId}/images/order`, { image_ids }).then((r) => r.data),
  /**
   * Deletes an image from a listing.
   * Calls `DELETE /v1/listings/{listingId}/images/{imageId}` on marketplace-service.
   */
  removeListingImage: (listingId: string, imageId: string) =>
    http.delete(`${API.marketplace}/v1/listings/${listingId}/images/${imageId}`).then(() => undefined),
  /**
   * Returns one listing by id.
   * Calls `GET /v1/listings/{id}` on marketplace-service.
   */
  getListing: (id: string) => http.get<Listing>(`${API.marketplace}/v1/listings/${id}`).then((r) => r.data),
  /**
   * Returns the host-only details of a listing.
   * Calls `GET /v1/listings/{id}/host-details` on marketplace-service.
   */
  hostListingDetails: (id: string) => http.get<ListingHostDetails>(`${API.marketplace}/v1/listings/${id}/host-details`).then((r) => r.data),
  /**
   * Updates the given fields of a listing.
   * Calls `PUT /v1/listings/{id}` on marketplace-service.
   */
  updateListing: (id: string, body: Record<string, unknown>) =>
    http.put<Listing>(`${API.marketplace}/v1/listings/${id}`, body).then((r) => r.data),
  /**
   * Returns a stored quote by id.
   * Calls `GET /v1/quotes/{id}` on marketplace-service.
   */
  getQuote: (id: string) =>
    http.get<Quote>(`${API.marketplace}/v1/quotes/${id}`).then((r) => r.data),
  /**
   * Books immediately from a quote; `idempotency_key` makes retries safe.
   * Calls `POST /v1/bookings` on marketplace-service.
   */
  confirmBooking: (quote_id: string, idempotency_key: string) =>
    http
      .post<Booking>(`${API.marketplace}/v1/bookings`, { quote_id, idempotency_key })
      .then((r) => r.data),
  /**
   * Lists the signed-in driver's bookings.
   * Calls `GET /v1/bookings/mine` on marketplace-service.
   */
  myBookings: () =>
    http.get<Booking[]>(`${API.marketplace}/v1/bookings/mine`).then((r) => r.data),
  /**
   * Lists the bookings of one listing (host view).
   * Calls `GET /v1/listings/{listingId}/bookings` on marketplace-service.
   */
  listingBookings: (listingId: string) =>
    http
      .get<Booking[]>(`${API.marketplace}/v1/listings/${listingId}/bookings`)
      .then((r) => r.data),
  /**
   * Cancels a booking.
   * Calls `POST /v1/bookings/{id}/cancel` on marketplace-service.
   */
  cancelBooking: (id: string) =>
    http.post<Booking>(`${API.marketplace}/v1/bookings/${id}/cancel`).then((r) => r.data),
  /**
   * Replaces a listing's availability windows.
   * Calls `PUT /v1/listings/{id}` on marketplace-service.
   */
  updateListingWindows: (id: string, windows: AvailabilityWindowCreate[]) =>
    http.put<Listing>(`${API.marketplace}/v1/listings/${id}`, { availability_windows: windows }).then((r) => r.data),
  /**
   * Sends a booking request from a quote that the host must approve.
   * Calls `POST /v1/bookings/requests` on marketplace-service.
   */
  requestBooking: (quote_id: string, idempotency_key: string) =>
    http
      .post<Booking>(`${API.marketplace}/v1/bookings/requests`, { quote_id, idempotency_key })
      .then((r) => r.data),
  /**
   * Host approves a booking request.
   * Calls `POST /v1/bookings/{id}/approve` on marketplace-service.
   */
  approveBooking: (id: string) =>
    http.post<Booking>(`${API.marketplace}/v1/bookings/${id}/approve`).then((r) => r.data),
  /**
   * Host declines a booking request.
   * Calls `POST /v1/bookings/{id}/decline` on marketplace-service.
   */
  declineBooking: (id: string) =>
    http.post<Booking>(`${API.marketplace}/v1/bookings/${id}/decline`).then((r) => r.data),
};

/** Text chat with the AI assistant (ai-service). */
export const assistantApi = {
  /**
   * Sends a chat message to the AI assistant; `conversation_id` continues an existing conversation.
   * Calls `POST /v1/assistant/query` on ai-service.
   */
  query: (message: string, conversation_id: string | null) =>
    http
      .post<AssistantResponse>(`${API.assistant}/v1/assistant/query`, {
        message,
        conversation_id,
      })
      .then((r) => r.data),
};

/** Result of converting speech to text. */
export interface VoiceTranscription {
  /** Id used to trace this request in the server logs. */
  request_id: string;
  /** Recognized text. */
  transcript: string;
  /** Language code the audio was recognized in. */
  language: string;
}

/** What the user asked for, as a structured search intent. */
export interface VoiceInterpretation {
  /** Id used to trace this request in the server logs. */
  request_id: string;
  /** The kind of request; `unsupported` means it was not understood or not allowed. */
  intent: "search_parking" | "refine_search" | "select_result" | "read_results" | "navigate" | "unsupported";
  /** How sure the model is about the interpretation. */
  confidence: "high" | "medium" | "low";
  /** Destination as spoken, before it is resolved to coordinates. */
  destination_text: string | null;
  /** Requested arrival or start time (ISO), if mentioned. */
  start_at: string | null;
  /** Requested parking duration in minutes, if mentioned. */
  duration_minutes: number | null;
  /** Maximum price per hour, if mentioned. */
  max_price_per_hour: number | null;
  /** Requested parking features. */
  filters: Array<"covered" | "private" | "ev" | "accessible">;
  /** Refinement of the previous results (for example "cheaper" or "next"). */
  follow_up: "cheaper" | "closer" | "next" | "previous" | "select_first" | "repeat" | null;
  /** True when the app should ask the user to confirm before acting. */
  needs_confirmation: boolean;
  /** Why the request was not interpreted normally, if it was not. */
  reason: "blocked_action" | "invalid_model_output" | "model_unavailable" | "empty_transcript" | null;
}

/** A spoken destination resolved to a real place. */
export interface VoiceResolution {
  /** Outcome of the lookup. */
  status: "resolved" | "ambiguous" | "not_found" | "out_of_area";
  /** Display name of the chosen place. */
  label: string | null;
  /** Latitude of the chosen place. */
  latitude: number | null;
  /** Longitude of the chosen place. */
  longitude: number | null;
  /** How the place was found: known landmark, geocoder, or snapped to one. */
  source: "landmark" | "geocoded" | "snapped" | null;
  /** The wording the user used for the place. */
  spoken_as: string | null;
  /** Distance to the matched landmark in metres, when snapped. */
  distance_to_landmark_m: number | null;
  /** How sure the match is. */
  confidence: "high" | "medium" | "low";
  /** True only when a city was named and the place is in another one. Anything else is used without asking. */
  confirm_recommended: boolean;
  /** Other places of the same name; the chosen one is not repeated. */
  candidates: { label: string; latitude: number; longitude: number }[];
  /** Id used to trace this request in the server logs. */
  request_id: string;
}

/** Voice search steps: speech to text, intent, and destination lookup (ai-service). */
export const voiceApi = {
  /**
   * `near` is the driver's position. It only chooses between places of the same name.
   * Calls `POST /v1/voice/resolve-destination` on ai-service.
   */
  resolve: (text: string, signal?: AbortSignal, near?: { lat: number; lon: number }) =>
    http
      .post<VoiceResolution>(`${API.assistant}/v1/voice/resolve-destination`, { text, near }, { timeout: 20_000, signal })
      .then((r) => r.data),
  /**
   * Turns a transcript into a structured search intent (destination, time, price, filters, follow-up).
   * Calls `POST /v1/voice/interpret` on ai-service.
   */
  interpret: (transcript: string, ctx: { hasResults: boolean; resultCount: number; language?: "he" | "en" }, signal?: AbortSignal) =>
    http
      .post<VoiceInterpretation>(
        `${API.assistant}/v1/voice/interpret`,
        { transcript, has_results: ctx.hasResults, result_count: ctx.resultCount, language: ctx.language ?? "he" },
        { timeout: 20_000, signal },
      )
      .then((r) => r.data),
  /**
   * Converts a recorded audio clip to text in the given language.
   * Calls `POST /v1/voice/transcriptions` on ai-service.
   */
  transcribe: (audio: Blob, language = "he-IL", signal?: AbortSignal) => {
    const body = new FormData();
    body.append("audio", audio, "voice.webm");
    body.append("language", language);
    return http
      .post<VoiceTranscription>(`${API.assistant}/v1/voice/transcriptions`, body, { timeout: 30_000, signal })
      .then((r) => r.data);
  },
};

/** Base path of the appeals endpoints on appeals-service. */
const appealsBase = `${API.appeals}/v1/appeals`;

/** Parking-ticket appeals: upload, extraction, draft, evidence and submission (appeals-service). */
export const appealsApi = {
  /**
   * Returns appeal metadata (supported grounds and limits).
   * Calls `GET /v1/appeals/meta` on appeals-service.
   */
  meta: () => http.get<AppealsMeta>(`${appealsBase}/meta`).then((r) => r.data),
  /** Lists the user's appeals. */
  list: () => http.get<AppealSummary[]>(appealsBase).then((r) => r.data),
  /**
   * Returns one appeal with its fields, evidence and drafts.
   * Calls `GET /v1/appeals/{id}` on appeals-service.
   */
  get: (id: string) => http.get<Appeal>(`${appealsBase}/${id}`).then((r) => r.data),
  /** Uploads a ticket file and starts extraction; `onProgress` receives 0 to 100. */
  upload: (file: File, onProgress?: (pct: number) => void) => {
    const form = new FormData();
    form.append("file", file);
    return http.post<Appeal>(appealsBase, form, {
      onUploadProgress: onProgress
        ? (e) => { if (e.total) onProgress(Math.round((e.loaded / e.total) * 100)); }
        : undefined,
    }).then((r) => r.data);
  },
  /**
   * Re-runs field extraction on the stored ticket.
   * Calls `POST /v1/appeals/{id}/extract` on appeals-service.
   */
  retryExtraction: (id: string) =>
    http.post<Appeal>(`${appealsBase}/${id}/extract`).then((r) => r.data),
  /**
   * Saves the user's corrections to the extracted ticket fields.
   * Calls `PUT /v1/appeals/{id}/fields` on appeals-service.
   */
  updateFields: (id: string, body: AppealFieldsUpdate) =>
    http.put<Appeal>(`${appealsBase}/${id}/fields`, body).then((r) => r.data),
  /**
   * Saves the appeal grounds, facts and evidence description.
   * Calls `PUT /v1/appeals/{id}/answers` on appeals-service.
   */
  updateAnswers: (id: string, body: { ground?: string; grounds?: string[]; facts: string; evidence: string; responses?: Record<string, string> }) =>
    http.put<Appeal>(`${appealsBase}/${id}/answers`, body).then((r) => r.data),
  /**
   * Attaches an evidence file to the appeal.
   * Calls `POST /v1/appeals/{id}/evidence` on appeals-service.
   */
  uploadEvidence: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return http.post(`${appealsBase}/${id}/evidence`, form).then((r) => r.data);
  },
  /**
   * Downloads an evidence file.
   * Calls `GET /v1/appeals/{id}/evidence/{documentId}` on appeals-service.
   */
  getEvidence: (id: string, documentId: string) =>
    http.get<Blob>(`${appealsBase}/${id}/evidence/${documentId}`, { responseType: "blob" }).then((r) => r.data),
  /**
   * Deletes an evidence file.
   * Calls `DELETE /v1/appeals/{id}/evidence/{documentId}` on appeals-service.
   */
  deleteEvidence: (id: string, documentId: string) =>
    http.delete(`${appealsBase}/${id}/evidence/${documentId}`).then((r) => r.data),
  /**
   * Generates the appeal text, deterministically or with the Bedrock model.
   * Calls `POST /v1/appeals/{id}/drafts` on appeals-service.
   */
  createDraft: (id: string, provider: "deterministic" | "bedrock" = "deterministic") => http.post<Appeal>(`${appealsBase}/${id}/drafts`, { provider }).then((r) => r.data),
  /**
   * Replaces the current draft text with the user's edit.
   * Calls `PUT /v1/appeals/{id}/drafts/current` on appeals-service.
   */
  editDraft: (id: string, body: string) =>
    http.put<Appeal>(`${appealsBase}/${id}/drafts/current`, { body }).then((r) => r.data),
  /**
   * Rewrites the draft (improve, formal, strengthen or shorten); `text_hash` guards against stale text.
   * Calls `POST /v1/appeals/{id}/drafts/revise` on appeals-service.
   */
  reviseDraft: (id: string, action: "improve" | "formal" | "strengthen" | "shorten", draft_id: string, text_hash: string) =>
    http.post<Appeal>(`${appealsBase}/${id}/drafts/revise`, { action, draft_id, text_hash }).then((r) => r.data),
  /**
   * Approves the exact draft text (checked by `text_hash`) for submission.
   * Calls `POST /v1/appeals/{id}/approve` on appeals-service.
   */
  approve: (id: string, draft_id: string, text_hash: string) =>
    http.post<Appeal>(`${appealsBase}/${id}/approve`, { draft_id, text_hash }).then((r) => r.data),
  /**
   * Builds the package used to prefill the municipal form for the demo or the real authority; needs `confirm`.
   * Calls `POST /v1/appeals/{id}/autofill` on appeals-service.
   */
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
  /**
   * Records that the user submitted the appeal, with the confirmation number.
   * Calls `POST /v1/appeals/{id}/mark-submitted` on appeals-service.
   */
  markSubmitted: (id: string, confirmation_number: string, idempotency_key: string) =>
    http
      .post<Appeal>(`${appealsBase}/${id}/mark-submitted`, {
        confirmation_number,
        idempotency_key,
        confirm: true,
      })
      .then((r) => r.data),
  /**
   * Cancels the appeal.
   * Calls `POST /v1/appeals/{id}/cancel` on appeals-service.
   */
  cancel: (id: string) => http.post<Appeal>(`${appealsBase}/${id}/cancel`).then((r) => r.data),
  /**
   * Downloads the original ticket file.
   * Calls `GET /v1/appeals/{id}/document` on appeals-service.
   */
  document: (id: string) =>
    http.get<Blob>(`${appealsBase}/${id}/document`, { responseType: "blob" }).then((r) => r.data),
  /**
   * Deletes the stored ticket file.
   * Calls `DELETE /v1/appeals/{id}/document` on appeals-service.
   */
  deleteDocument: (id: string) =>
    http.delete(`${appealsBase}/${id}/document`).then(() => undefined),
};

/** Per-spot occupancy of camera-equipped lots (cv-edge-service). */
export const spotsApi = {
  /**
   * Lists the lots that have a per-spot camera.
   * Calls `GET /v1/cv/spots/lots` on cv-edge-service.
   */
  listLots: () => http.get<SpotLot[]>(`${API.cv}/v1/cv/spots/lots`).then((r) => r.data),
  /**
   * Short-lived token for the MJPEG <img> stream (an <img> cannot send the auth header).
   * Calls `POST /v1/cv/spots/lots/{key}/stream-token` on cv-edge-service.
   */
  streamToken: (key: string) =>
    http
      .post<{ token: string; expires_in_s: number }>(`${API.cv}/v1/cv/spots/lots/${encodeURIComponent(key)}/stream-token`)
      .then((r) => r.data),
  /**
   * Latest frame with free (green) and occupied (red) spots drawn on it.
   * Calls `GET /v1/cv/spots/lots/{key}/frame` on cv-edge-service.
   */
  frame: (key: string) =>
    http
      .get<Blob>(`${API.cv}/v1/cv/spots/lots/${encodeURIComponent(key)}/frame`, { responseType: "blob" })
      .then((r) => r.data),
};
