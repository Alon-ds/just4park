/**
 * Maps the real backend responses (`POST /v1/lots/search/v2`, `GET /v1/lots/{id}`) to the mobile `Lot`.
 * Rules mirror the web app: an unverified price is never shown as a price, and availability is only
 * shown as a status when the evidence is live, fresh and not stale.
 */
import type { AppealSummary, Booking, Lot, SavedLot, SavedPlace, SearchQuery } from "./types";

type Rec = Record<string, unknown>;

const FRESH_MINUTES = 10;
const STATUSES = new Set(["AVAILABLE", "LIMITED", "FULL", "CLOSED"]);

const rec = (v: unknown): Rec | null => (typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Rec) : null);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === "string" && v !== "" ? v : null);

/** Same validity rule as the web app's `knownPriceAgorot`. */
function knownTotalAgorot(price: Rec | null): number | null {
  if (!price) return null;
  const total = num(price.total_agorot);
  if (total === null) return null;
  if (price.status === "exact" && price.tariff_confidence !== "verified") return null;
  if (price.status === "estimated" && price.tariff_confidence !== "published_estimate") return null;
  if (price.status !== "exact" && price.status !== "estimated") return null;
  return total;
}

/** Search results call the tier `tier` on availability and `status` on current occupancy. */
function evidenceStatus(evidence: Rec | null): Lot["status"] {
  if (!evidence) return "UNKNOWN";
  const tier = str(evidence.tier) ?? str(evidence.status);
  if (!tier || !STATUSES.has(tier)) return "UNKNOWN";
  if (tier === "CLOSED") return "CLOSED";
  const freshness = num(evidence.freshness_minutes);
  const confidence = num(evidence.confidence);
  const fresh =
    evidence.source === "live" &&
    evidence.is_stale !== true &&
    freshness !== null &&
    freshness >= 0 &&
    freshness <= FRESH_MINUTES &&
    confidence !== null &&
    confidence > 0;
  return fresh ? (tier as Lot["status"]) : "UNKNOWN";
}

function minutes(leg: Rec | null): number | null {
  const seconds = leg && leg.status === "exact" ? num(leg.duration_seconds) : null;
  return seconds === null ? null : Math.max(1, Math.round(seconds / 60));
}

export function recommendedToLot(raw: unknown): Lot | null {
  const lot = rec(raw);
  const id = str(lot?.lot_id);
  const lat = num(lot?.lat);
  const lon = num(lot?.lon);
  if (!lot || !id || lat === null || lon === null) return null;

  const price = rec(lot.price);
  const total = knownTotalAgorot(price);
  const walking = rec(lot.walking);
  return {
    id,
    name: str(lot.name) ?? id,
    address: str(lot.address) ?? undefined,
    lat,
    lng: lon,
    status: evidenceStatus(rec(lot.current_occupancy) ?? rec(lot.availability)),
    availableNow: null,
    capacity: null,
    predicted: null,
    price: total === null ? null : { total: total / 100, currency: "ILS", isEstimated: price?.status === "estimated" },
    driveMinutes: minutes(rec(lot.driving)),
    walkMinutes: minutes(walking),
    walkDistanceM: num(walking?.distance_meters),
    tariff: null,
    isPrivate: false,
    isDemo: lot.is_demo === true,
  };
}

export function searchResponseToLots(raw: unknown): Lot[] {
  const list = rec(raw)?.recommendations;
  if (!Array.isArray(list)) return [];
  return list.map(recommendedToLot).filter((lot): lot is Lot => lot !== null);
}

export function lotOutToLot(raw: unknown): Lot {
  const lot = rec(raw);
  const id = str(lot?.id);
  const lat = num(lot?.lat);
  const lon = num(lot?.lon);
  if (!lot || !id || lat === null || lon === null) throw new Error("Unexpected lot response");
  return {
    id,
    name: str(lot.name) ?? id,
    address: str(lot.address) ?? undefined,
    lat,
    lng: lon,
    status: evidenceStatus({ status: lot.status, source: lot.source, is_stale: lot.is_stale, freshness_minutes: lot.freshness_minutes, confidence: lot.confidence }),
    availableNow: num(lot.free_spots),
    capacity: num(lot.capacity),
    predicted: null,
    price: null,
    driveMinutes: null,
    walkMinutes: null,
    walkDistanceM: null,
    tariff: null,
    isPrivate: false,
    isDemo: lot.is_demo === true,
  };
}

/** The request body the web app sends for a public-lot search. */
export function buildSearchRequest(q: SearchQuery): Record<string, unknown> {
  const origin = q.origin ?? null;
  return {
    destination: { lat: q.destination.lat, lon: q.destination.lng },
    origin: origin ? { lat: origin.lat, lon: origin.lng } : null,
    departure_at: q.departAt ?? undefined,
    duration_minutes: q.durationMinutes,
    radius_m: q.radiusMeters ?? 800,
    include_unknown_price_alternatives: false,
    parking_kind: q.parkingKind ?? "public",
    routing_enabled: origin !== null,
  };
}

/** Detail data from the lot endpoint plus the price and travel times from the search that found the lot. */
export function mergeLotDetail(detail: Lot, fromSearch: Lot | undefined): Lot {
  if (!fromSearch) return detail;
  return {
    ...detail,
    price: fromSearch.price,
    isDemo: detail.isDemo || fromSearch.isDemo,
    driveMinutes: fromSearch.driveMinutes,
    walkMinutes: fromSearch.walkMinutes,
    walkDistanceM: fromSearch.walkDistanceM,
  };
}

/** Same grouping as the web app: these statuses are still going to happen or are happening now. */
const ACTIVE_BOOKING_STATUSES = new Set(["confirmed", "held", "quoted", "in_use", "pending"]);

export function isActiveBooking(booking: Booking): boolean {
  return ACTIVE_BOOKING_STATUSES.has(booking.status);
}

/** Only these can be navigated to: the driver has a confirmed or running reservation. */
export function canNavigateToBooking(booking: Booking): boolean {
  return booking.status === "confirmed" || booking.status === "in_use";
}

export function bookingsFromResponse(raw: unknown): Booking[] {
  if (!Array.isArray(raw)) return [];
  const out: Booking[] = [];
  for (const item of raw) {
    const b = rec(item);
    const id = str(b?.id);
    const startAt = str(b?.start_at);
    const endAt = str(b?.end_at);
    const navLat = num(b?.nav_lat);
    const navLon = num(b?.nav_lon);
    if (!b || !id || !startAt || !endAt || navLat === null || navLon === null) continue;
    const total = typeof b.total === "string" || typeof b.total === "number" ? Number(b.total) : NaN;
    out.push({
      id,
      listingId: str(b.listing_id) ?? "",
      startAt,
      endAt,
      status: str(b.status) ?? "unknown",
      paymentStatus: str(b.payment_status) ?? "unknown",
      navLat,
      navLng: navLon,
      total: Number.isFinite(total) ? total : null,
      groupId: str(b.booking_group_id),
    });
  }
  return out;
}

/** Active reservations soonest first; everything else newest first. */
export function splitBookings(bookings: Booking[]): { active: Booking[]; past: Booking[] } {
  const time = (b: Booking) => new Date(b.startAt).getTime();
  const active = bookings.filter(isActiveBooking).sort((a, b) => time(a) - time(b));
  const past = bookings.filter((b) => !isActiveBooking(b)).sort((a, b) => time(b) - time(a));
  return { active, past };
}

export function appealsFromResponse(raw: unknown): AppealSummary[] {
  if (!Array.isArray(raw)) return [];
  const out: AppealSummary[] = [];
  for (const item of raw) {
    const a = rec(item);
    const id = str(a?.id);
    const createdAt = str(a?.created_at);
    if (!a || !id || !createdAt) continue;
    out.push({
      id,
      status: str(a.status) ?? "unknown",
      ticketNumber: str(a.ticket_number),
      authority: str(a.authority),
      violationDate: str(a.violation_date),
      createdAt,
      submissionReference: str(a.submission_reference),
    });
  }
  return out.sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime());
}

/** Saved lots, newest saved first. */
export function savedLotsFromResponse(raw: unknown): SavedLot[] {
  if (!Array.isArray(raw)) return [];
  const out: SavedLot[] = [];
  for (const item of raw) {
    const l = rec(item);
    const lotId = str(l?.lot_id);
    const lat = num(l?.lat);
    const lon = num(l?.lon);
    const savedAt = str(l?.saved_at);
    if (!l || !lotId || lat === null || lon === null || !savedAt) continue;
    out.push({ lotId, name: str(l.name) ?? lotId, lat, lng: lon, address: str(l.address), savedAt });
  }
  return out.sort((a, b) => new Date(b.savedAt).getTime() - new Date(a.savedAt).getTime());
}

export function savedPlaceFromResponse(raw: unknown): SavedPlace | null {
  const p = rec(raw);
  const id = str(p?.id);
  const lat = num(p?.lat);
  const lon = num(p?.lon);
  if (!p || !id || lat === null || lon === null) return null;
  return {
    id,
    slot: p.slot === "home" || p.slot === "work" ? p.slot : null,
    name: str(p.name) ?? "",
    address: typeof p.address === "string" ? p.address : "",
    lat,
    lng: lon,
  };
}

/** In the order the server returns them (oldest first). */
export function savedPlacesFromResponse(raw: unknown): SavedPlace[] {
  if (!Array.isArray(raw)) return [];
  return raw.map(savedPlaceFromResponse).filter((place): place is SavedPlace => place !== null);
}

