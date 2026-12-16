/**
 * Maps the real backend responses (`POST /v1/lots/search/v2`, `GET /v1/lots/{id}`) to the mobile `Lot`.
 * Rules mirror the web app: an unverified price is never shown as a price, and availability is only
 * shown as a status when the evidence is live, fresh and not stale.
 */
import type { Lot, SearchQuery } from "./types";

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
    parking_kind: "public",
    routing_enabled: origin !== null,
  };
}

/** Detail data from the lot endpoint plus the price and travel times from the search that found the lot. */
export function mergeLotDetail(detail: Lot, fromSearch: Lot | undefined): Lot {
  if (!fromSearch) return detail;
  return {
    ...detail,
    price: fromSearch.price,
    driveMinutes: fromSearch.driveMinutes,
    walkMinutes: fromSearch.walkMinutes,
    walkDistanceM: fromSearch.walkDistanceM,
  };
}
