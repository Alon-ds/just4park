// Mirrors services/shared/schemas/*.py. Decimals are serialised as strings by FastAPI;
// datetimes are ISO-8601 strings.

export type LotStatus = "AVAILABLE" | "LIMITED" | "FULL" | "CLOSED" | "UNKNOWN";
export type PackageType = "hourly" | "daily" | "nightly" | "monthly";
export type ListingState = "draft" | "active" | "paused";

export interface User {
  id: string;
  email: string;
  roles: string[];
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface Lot {
  id: string;
  name: string;
  lat: number;
  lon: number;
  city: string;
  status: LotStatus;
  /** "live" | "sample" (demo data) | "forecast" | "none" (see occupancy provider) */
  source: string;
  freshness_minutes: number | null;
  calculated_at?: string | null;
  fetched_at?: string | null;
  is_stale: boolean;
  tariff_day: number | null;
  tariff_night: number | null;
  tariff_daily?: number | null;
  tariff_day_text?: string | null;
  tariff_night_text?: string | null;
  tariff_daily_text?: string | null;
  tariff_notes?: string | null;
  address?: string | null;
  opening_hours?: string | null;
  confidence: number | null;
  capacity?: number | null;
  /** Gate-camera lots only: free spots in the latest count. */
  free_spots?: number | null;
  distance_m: number | null;
  score: number | null;
}

export interface LotSearchResult {
  lots: Lot[];
  partial_error: string | null;
}

export interface CoordV2 {
  lat: number;
  lon: number;
}

export interface SearchRequestV2 {
  destination: CoordV2;
  origin?: CoordV2 | null;
  departure_at?: string | null;
  arrival_at?: string | null;
  exit_at?: string | null;
  duration_minutes?: number | null;
  radius_m?: number;
  max_walking_distance_m?: number | null;
  city?: string;
  max_total_agorot?: number | null;
  include_unknown_price_alternatives?: boolean;
  parking_kind?: "public" | "private" | "both";
  routing_enabled?: boolean;
}

export interface JourneyLeg {
  duration_seconds: number | null;
  status: "exact" | "unavailable";
  provider: string | null;
  distance_meters?: number | null;
  calculated_at?: string | null;
  geometry?: CoordV2[] | null;
}

export interface PriceEstimate {
  total_agorot: number | null;
  status: "exact" | "estimated" | "unavailable";
  tariff_confidence: "verified" | "published_estimate" | "partial" | "unknown";
  billed_hours: number | null;
  capped_by_daily_maximum: boolean;
  unavailable_reason: string | null;
  tariff_source: string | null;
  tariff_source_url: string | null;
  tariff_verified_at: string | null;
  tariff_observed_at: string | null;
  applied_tariff_rules: string[];
  limitations: string[];
}

export interface AvailabilityEvidence {
  tier: "AVAILABLE" | "LIMITED" | "FULL" | "CLOSED" | "UNKNOWN";
  source: "live" | "forecast" | "sample" | "none";
  observed_at?: string | null;
  is_stale: boolean;
  freshness_minutes: number | null;
  confidence: number;
}

export interface ArrivalPrediction {
  predicted_status: "AVAILABLE" | "LIMITED" | "FULL" | "UNKNOWN";
  target_arrival_at: string | null;
  issued_at: string | null;
  horizon_minutes: number | null;
  model_horizon_minutes: number | null;
  availability_probability: number | null;
  confidence: number | null;
  reliability: "high" | "medium" | "low" | "insufficient_data";
  serving_mode: "production" | "shadow" | "experimental" | "synthetic" | "unavailable";
  evidence_volume: number;
  effective_sample_size: number | null;
  contributing_factors: string[];
  model_version: string | null;
  source: string | null;
  limitations: string[];
  unavailable_reason: string | null;
  validated_for_production: boolean;
  estimate_source?: "model" | "current_persistence" | "lot_history" | "synthetic_history" | "broad_lot_history" | "regional_history" | "last_known" | "no_evidence";
  evidence_timestamp?: string | null;
  estimate_type?: string;
  research_only?: boolean;
}

export interface RankingExplanation {
  score: number;
  availability_score: number;
  price_score: number;
  drive_score: number;
  walk_score: number;
  distance_score: number;
  reasons: string[];
  missing: string[];
  limitations: string[];
}

export interface RecommendedLot {
  lot_id: string;
  name: string;
  lat: number;
  lon: number;
  address: string | null;
  parking_arrival_at: string | null;
  destination_arrival_at: string | null;
  driving: JourneyLeg;
  walking: JourneyLeg;
  price: PriceEstimate;
  availability: AvailabilityEvidence;
  current_occupancy?: AvailabilityEvidence | null;
  arrival_prediction?: ArrivalPrediction | null;
  /** Exact counts, only for counted lots whose current occupancy is known. */
  capacity?: number | null;
  free_spots?: number | null;
  /** Simulated lot: always labelled as a demo. */
  is_demo?: boolean;
  distance_m: number;
  ranking: RankingExplanation;
}

export interface SearchResponseV2 {
  recommendations: RecommendedLot[];
  unknown_price_alternatives?: RecommendedLot[];
  total_candidates: number;
  shortlisted: number;
  routing_active: boolean;
  generated_at: string;
  constraint_messages: string[];
  degradation_messages: string[];
}

export interface ListingSearchItem {
  id: string;
  lat: number;
  lon: number;
  city: string;
  access_type: string;
  package_type: PackageType;
  distance_m: number;
  total: string;
  listing_metadata: ListingMetadata | null;
  images: ListingImage[];
}

export interface ListingMetadata {
  demo?: boolean;
  demo_label?: string;
  demo_listing_id?: string;
  title?: string;
  area?: string;
  description?: string;
  dimensions?: string;
  image_url?: string;
  gallery_image_urls?: string[];
  amenities?: string[];
  price_ils?: Partial<Record<PackageType, number>>;
  coordinates_approximate?: boolean;
  navigation_enabled?: boolean;
  approved_demo_media?: {
    asset_key: string;
    image_id: string;
    filename: string;
    sha256: string;
    alt_he: string;
    ai_generated: boolean;
    illustrative_only: boolean;
  };
}

export interface ListingImage {
  id: string;
  listing_id: string;
  content_type: string;
  size_bytes: number;
  position: number;
  is_cover: boolean;
  url: string;
}

export interface AvailabilityWindow {
  id: string;
  start_at: string;
  end_at: string;
  package_type: PackageType;
  price: string;
}

export interface AvailabilityWindowCreate {
  start_at: string;
  end_at: string;
  package_type: PackageType;
  price: number;
}

export interface Listing {
  id: string;
  host_id: string;
  lat: number;
  lon: number;
  city: string;
  access_type: string;
  state: ListingState;
  vehicle_limits: Record<string, unknown> | null;
  parking_right_type: string | null;
  rental_eligibility: string | null;
  listing_metadata: ListingMetadata | null;
  availability_windows: AvailabilityWindow[];
}

export interface ListingHostDetails extends Listing {
  access_instructions: string | null;
}

export interface ListingCreate {
  lat: number;
  lon: number;
  access_type: string;
  parking_right_type: string;
  rental_eligibility: string;
  availability_windows: AvailabilityWindowCreate[];
}

export interface Quote {
  id: string;
  listing_id: string;
  start_at: string;
  end_at: string;
  total: string;
  expires_at: string;
}

export interface Booking {
  id: string;
  listing_id: string;
  start_at: string;
  end_at: string;
  status: string;
  payment_status: string;
  nav_lat: number;
  nav_lon: number;
  total: string;
  created_at?: string | null;
  booking_group_id?: string | null;
}

export type Slot = "day" | "night";
export type SlotState = "free" | "booked" | "closed";

/** One date of a listing's driver calendar: slot states only, never booking details. */
export interface CalendarDay {
  date: string;
  day: SlotState;
  night: SlotState;
  day_price: string | null;
  night_price: string | null;
}

export interface ListingCalendar {
  listing_id: string;
  monthly_price: string | null;
  days: CalendarDay[];
}

export interface SlotRangeBooking {
  booking_group_id: string;
  listing_id: string;
  slot: Slot;
  start_date: string;
  end_date: string;
  nights_or_days: number;
  total: string;
  bookings: Booking[];
}

export interface Routine {
  id: string;
  user_id: string;
  label: string;
  destination_lat: number;
  destination_lon: number;
  /** 0 = Sunday ... 6 = Saturday */
  day_of_week: number;
  /** "HH:MM", Asia/Jerusalem */
  departure_time: string;
  city: string;
  enabled: boolean;
  origin_lat: number | null;
  origin_lon: number | null;
  /** Multiple matching days; null means use day_of_week (legacy) */
  days_of_week: number[] | null;
  duration_minutes: number | null;
  max_budget_agorot: number | null;
  radius_m: number | null;
  parking_kind: "public" | "private" | "both" | null;
}

export interface RoutineCreate {
  label: string;
  destination_lat: number;
  destination_lon: number;
  day_of_week: number;
  departure_time: string;
  enabled?: boolean;
  origin_lat?: number | null;
  origin_lon?: number | null;
  days_of_week?: number[] | null;
  duration_minutes?: number | null;
  max_budget_agorot?: number | null;
  radius_m?: number | null;
  parking_kind?: "public" | "private" | "both" | null;
}

export interface SavedLocation {
  id: string;
  slot: "home" | "work" | null;
  name: string;
  address: string;
  lat: number;
  lon: number;
}

/** A bookmarked public lot: static details only; live availability comes from the lot endpoint. */
export interface SavedLotOut {
  lot_id: string;
  name: string;
  lat: number;
  lon: number;
  address: string | null;
  city: string;
  saved_at: string;
}

export interface SavedLocationCreate {
  slot?: "home" | "work" | null;
  name: string;
  address: string;
  lat: number;
  lon: number;
}

export interface PendingAction {
  type: string;
  quote_id?: string;
  [key: string]: unknown;
}

export interface AssistantResponse {
  response: string;
  sources: string[];
  tool_calls: string[];
  trace_id: string;
  conversation_id: string;
  pending_action: PendingAction | null;
}

export interface ApiErrorBody {
  error: { code: string; message: string; details: unknown };
}

// --- appeals (services/shared/schemas/appeal.py) ---

export type AppealStatus =
  | "uploaded"
  | "extracted"
  | "confirmed"
  | "drafted"
  | "approved"
  | "pending_user_submit"
  | "submitted_by_user"
  | "cancelled";

export interface AppealField {
  value: string | null;
  confidence: number | null;
  uncertain: boolean;
  problem: string | null;
  source: "extracted" | "user" | "inferred_location";
  validation_status?:
    | "valid"
    | "low_confidence"
    | "missing"
    | "invalid"
    | "conflicting"
    | "inferred"
    | "user_confirmed"
    | "unsupported";
}

export interface AppealRule {
  id: string;
  title: string;
  text: string;
  source: string;
}

export interface AppealQuestion {
  key: string;
  text: string;
  blocking: boolean;
}

export interface AppealQuestionnaireField {
  key: string;
  label: string;
  input_type: "text" | "choice" | "date";
  options: string[];
  required: boolean;
  value: string;
}

export interface AppealDraft {
  id: string;
  version: number;
  body: string;
  text_hash: string;
  citations: { id: string; title: string; source: string; quote: string }[];
  edited_by_user: boolean;
  approved: boolean;
  unfilled_placeholders: string[];
  generation_metadata?: {
    provider?: string;
    edited_by_user?: boolean;
    requires_user_confirmation?: boolean;
    warnings?: string[];
    missing_information?: string[];
    conflicts?: string[];
    previous_body?: string;
  };
}

export interface Appeal {
  id: string;
  status: AppealStatus;
  fields: Record<string, AppealField>;
  classification?: {
    status: "classified" | "unknown" | "unsupported" | "conflict";
    kind: string;
    candidates: string[];
    normalized_authority: string | null;
    conflicts: string[];
    evidence: string[];
    provenance: "deterministic_rules";
    uncertain: boolean;
    supported: boolean;
    legal_procedure: null;
  } | null;
  ground: string | null;
  grounds?: string[];
  facts: string | null;
  evidence: string | null;
  responses?: Record<string, string>;
  case_summary?: string;
  review: {
    deadline: { deadline: string; days_left: number; status: "ok" | "soon" | "passed" } | null;
    route: AppealRule | null;
    rules: AppealRule[];
    questions: AppealQuestion[];
    questionnaire?: AppealQuestionnaireField[];
    warnings: string[];
    can_draft: boolean;
  };
  draft: AppealDraft | null;
  document: {
    content_type: string;
    size_bytes: number;
    uploaded_at: string;
    purge_after: string;
    deleted: boolean;
  } | null;
  evidence_documents?: {
    id: string;
    content_type: string;
    size_bytes: number;
    uploaded_at: string;
    purge_after: string;
    deleted: boolean;
  }[];
  extraction_ok: boolean;
  autofill_target: string | null;
  autofill_sites: ("demo" | "authority" | "municipal")[];
  submission_reference: string | null;
  submitted_at: string | null;
  created_at: string;
  disclaimer: string;
}

export interface AppealSummary {
  id: string;
  status: AppealStatus;
  ticket_number: string | null;
  authority: string | null;
  violation_date: string | null;
  created_at: string;
  submission_reference: string | null;
}

export interface AppealsMeta {
  grounds: { key: string; label: string }[];
  authorities: { key: string; label: string }[];
  disclaimer: string;
  drafting_provider?: "deterministic" | "bedrock";
}

export interface AppealFieldsUpdate {
  ticket_number: string;
  authority: string;
  violation_date: string;
  violation_time?: string | null;
  violation_reason: string;
  violation_code?: string | null;
  vehicle_plate?: string | null;
  location?: string | null;
  amount?: string | null;
  inspector_note?: string | null;
  payment_deadline?: string | null;
  applicant_full_name?: string | null;
  applicant_id_number?: string | null;
  applicant_address?: string | null;
  vehicle_owner_name?: string | null;
  applicant_phone?: string | null;
  applicant_email?: string | null;
}

export interface AutofillPackage {
  version: number;
  appeal_id: string;
  target: "demo" | "authority";
  is_demo: boolean;
  start_url: string;
  note: string;
  fields: { key: string; title: string; labels: string[]; value: string }[];
  never_submit: true;
}

/** Gate camera (cv-edge-service + public-lots-service gate counting). */
export interface GateCount {
  lot_id: string;
  capacity: number;
  occupied: number;
  free_spots: number;
  status: LotStatus;
  applied: boolean;
}

export interface CvVideo {
  id: string;
  filename: string;
  size_bytes: number;
  duration_s: number;
  is_sample: boolean;
}

/** Normalised frame coordinates (0..1, origin top-left). */
export interface GateLineDraft {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  invert: boolean;
}

export type CvRunStatus = "running" | "done" | "stopped" | "failed";

export interface CvRunEvent {
  type: "entered" | "exited";
  track_id: number;
  confidence: number;
  video_time_s: number;
  free_spots: number | null;
  at: string;
}

export interface CvRun {
  id: string;
  lot_id: string;
  video_id: string;
  status: CvRunStatus;
  frames_done: number;
  frames_total: number;
  video_time_s: number;
  entered: number;
  exited: number;
  occupancy: GateCount | null;
  events: CvRunEvent[];
  error: string | null;
}

export type VehicleType = "car" | "motorcycle" | "suv" | "truck";
export type ParkingKind = "public" | "private" | "both";

export interface SearchFormState {
  destinationLabel: string;
  destinationLat: number | null;
  destinationLon: number | null;
  departureAt: string; // datetime-local value
  arrivalAt: string; // datetime-local value
  arrivalIsManual: boolean;
  /** When true the user has set a fixed exit time; when false exitAt = arrivalAt + durationMinutes */
  exitTimeFixed: boolean;
  exitAt: string; // datetime-local value
  durationMinutes: number; // used when exitTimeFixed is false
  radiusM: number;
  maxWalkingDistanceM: number | null;
  parkingKind: ParkingKind;
}

export type SpotLotStatus = "live" | "stale" | "starting" | "error";

/** Per-spot occupancy of a lot watched by a whole-lot camera (cv-edge-service /v1/cv/spots). */
export interface SpotLot {
  key: string;
  name: string;
  status: SpotLotStatus;
  total: number;
  occupied: number | null;
  free: number | null;
  occupancy_pct: number | null;
  updated_at: number | null;
  age_s: number | null;
  video_time_s: number | null;
  spots: boolean[];
  history: [number, number][];
  error: string | null;
}
