import type {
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
  SearchResponseV2,
  TokenResponse,
  User,
  VehicleType,
} from "../types";
import { API, http } from "./client";
import type { ForecastResult } from "../lib/forecast-contract";
import type { PriceQuote, PriceQuoteRequest } from "../lib/pricing-contract";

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

export const lotsApi = {
  drivingEta: (origin: { lat: number; lon: number }, destination: { lat: number; lon: number }, departure_at: string) =>
    http.post<{ arrival_at: string; duration_seconds: number; source?: string; computed_at?: string; traffic_data_available?: boolean }>(`${API.lots}/v1/navigation/driving-eta`, {
      origin,
      destination,
      departure_at,
    }).then((r) => r.data),
  search: (p: SearchParams) =>
    http.get<LotSearchResult>(`${API.lots}/v1/lots/search`, { params: p }).then((r) => r.data),
  searchV2: (body: SearchRequestV2) =>
    http.post<SearchResponseV2>(`${API.lots}/v1/lots/search/v2`, body).then((r) => r.data),
  get: (id: string) =>
    http.get<Lot>(`${API.lots}/v1/lots/${encodeURIComponent(id)}`).then((r) => r.data),
  quote: (body: PriceQuoteRequest) =>
    http.post<PriceQuote>(`${API.lots}/v1/pricing/quote`, body).then((r) => r.data),
  forecast: (lotId: string, arrivalAt: string): Promise<ForecastResult> =>
    http
      .get(`${API.lots}/v1/lots/${encodeURIComponent(lotId)}/forecast`, {
        params: { arrival_at: arrivalAt },
      })
      .then((r) => {
        const d = r.data as Record<string, unknown>;
        return {
          lotId: d.lot_id as string,
          arrivalAt: d.arrival_at as string,
          issuedAt: d.issued_at as string,
          predictedStatus: d.predicted_status as ForecastResult["predictedStatus"],
          availabilityProbability: d.availability_probability as number | null,
          predictionInterval: d.prediction_interval as [number, number] | null,
          reliability: d.reliability as ForecastResult["reliability"],
          modelVersion: d.model_version as string,
          evidenceVolume: d.evidence_volume as number,
          contributingFactors: d.contributing_factors as string[],
        };
      }),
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
  createListing: (body: ListingCreate) =>
    http.post<Listing>(`${API.marketplace}/v1/listings/drafts`, body).then((r) => r.data),
  setListingState: (id: string, state: ListingState) =>
    http.put<Listing>(`${API.marketplace}/v1/listings/${id}`, { state }).then((r) => r.data),
  createQuote: (listing_id: string, start_at: string, end_at: string) =>
    http
      .post<Quote>(`${API.marketplace}/v1/quotes`, { listing_id, start_at, end_at })
      .then((r) => r.data),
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
  updateAnswers: (id: string, body: { ground: string; facts: string; evidence: string }) =>
    http.put<Appeal>(`${appealsBase}/${id}/answers`, body).then((r) => r.data),
  createDraft: (id: string) => http.post<Appeal>(`${appealsBase}/${id}/drafts`).then((r) => r.data),
  editDraft: (id: string, body: string) =>
    http.put<Appeal>(`${appealsBase}/${id}/drafts/current`, { body }).then((r) => r.data),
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
