import type {
  ArrivalPrediction,
  AvailabilityEvidence,
  CoordV2,
  JourneyLeg,
  PriceEstimate,
  RecommendedLot,
  SearchResponseV2,
  RankingExplanation,
} from "../types";

/** An object whose values have not been checked yet. */
type UnknownRecord = Record<string, unknown>;

/** Allowed values for each enumerated field; anything else is replaced by a safe default. */
const TIERS = new Set(["AVAILABLE", "LIMITED", "FULL", "CLOSED", "UNKNOWN"]);
const PREDICTED_STATUSES = new Set(["AVAILABLE", "LIMITED", "FULL", "UNKNOWN"]);
const SOURCES = new Set(["live", "forecast", "sample", "none"]);
const PREDICTION_MODES = new Set(["production", "shadow", "experimental", "synthetic", "unavailable"]);
const RELIABILITIES = new Set(["high", "medium", "low", "insufficient_data"]);

/** Returns `value` as an object, or null if it is not a plain object. */
function record(value: unknown): UnknownRecord | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? value as UnknownRecord
    : null;
}

/** Returns `value` if it is a string, otherwise null. */
function stringOrNull(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

/** Keeps only the string items of an array; anything else gives []. */
function stringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

/** Returns `value` if it is a finite number, otherwise null. */
function finiteNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** Returns `value` if it is one of `choices`, otherwise `fallback`. */
function enumValue<T extends string>(value: unknown, choices: Set<string>, fallback: T): T {
  return typeof value === "string" && choices.has(value) ? value as T : fallback;
}

/** Cleans an availability reading (tier, source, freshness, confidence); null if not an object. */
function normalizeEvidence(value: unknown): AvailabilityEvidence | null {
  const raw = record(value);
  if (!raw) return null;
  const tier = enumValue<AvailabilityEvidence["tier"]>(raw.tier ?? raw.status, TIERS, "UNKNOWN");
  const confidence = finiteNumber(raw.confidence);
  const freshness = finiteNumber(raw.freshness_minutes);
  return {
    tier,
    source: enumValue<AvailabilityEvidence["source"]>(raw.source, SOURCES, "none"),
    observed_at: stringOrNull(raw.observed_at),
    is_stale: raw.is_stale === true,
    freshness_minutes: freshness !== null && freshness >= 0 ? freshness : null,
    confidence: confidence !== null && confidence >= 0 && confidence <= 1 ? confidence : 0,
  };
}

/** Cleans an arrival forecast; invalid numbers become null and unknown enums get safe defaults. */
function normalizePrediction(value: unknown): ArrivalPrediction | null {
  const raw = record(value);
  if (!raw) return null;
  const probability = finiteNumber(raw.availability_probability);
  const confidence = finiteNumber(raw.confidence);
  const effectiveSampleSize = finiteNumber(raw.effective_sample_size);
  const horizon = finiteNumber(raw.horizon_minutes);
  const modelHorizon = finiteNumber(raw.model_horizon_minutes);
  const evidenceVolume = finiteNumber(raw.evidence_volume);
  return {
    predicted_status: enumValue<ArrivalPrediction["predicted_status"]>(
      raw.predicted_status,
      PREDICTED_STATUSES,
      "UNKNOWN",
    ),
    target_arrival_at: stringOrNull(raw.target_arrival_at),
    issued_at: stringOrNull(raw.issued_at),
    horizon_minutes: horizon !== null && Number.isInteger(horizon) ? horizon : null,
    model_horizon_minutes: modelHorizon !== null && Number.isInteger(modelHorizon) ? modelHorizon : null,
    availability_probability: probability !== null && probability >= 0 && probability <= 1 ? probability : null,
    confidence: confidence !== null && confidence >= 0 && confidence <= 1 ? confidence : null,
    reliability: enumValue(raw.reliability, RELIABILITIES, "insufficient_data"),
    serving_mode: enumValue(raw.serving_mode, PREDICTION_MODES, "unavailable"),
    evidence_volume: evidenceVolume !== null && evidenceVolume >= 0 ? evidenceVolume : 0,
    effective_sample_size: effectiveSampleSize !== null && effectiveSampleSize >= 0 ? effectiveSampleSize : null,
    contributing_factors: stringArray(raw.contributing_factors),
    model_version: stringOrNull(raw.model_version),
    source: stringOrNull(raw.source),
    limitations: stringArray(raw.limitations),
    unavailable_reason: stringOrNull(raw.unavailable_reason),
    validated_for_production: raw.validated_for_production === true
      && probability !== null && probability >= 0 && probability <= 1
      && raw.predicted_status !== "UNKNOWN" && PREDICTED_STATUSES.has(String(raw.predicted_status)),
    estimate_source: ["model", "current_persistence", "lot_history", "synthetic_history", "broad_lot_history", "regional_history", "last_known"].includes(String(raw.estimate_source))
      ? raw.estimate_source as ArrivalPrediction["estimate_source"] : "no_evidence",
    evidence_timestamp: stringOrNull(raw.evidence_timestamp),
    estimate_type: typeof raw.estimate_type === "string" ? raw.estimate_type : "none",
    research_only: raw.research_only !== false,
  };
}

/** Cleans a price estimate; only non-negative whole agorot amounts are kept. */
function normalizePrice(value: unknown): PriceEstimate {
  const raw = record(value) ?? {};
  const total = finiteNumber(raw.total_agorot);
  const billedHours = finiteNumber(raw.billed_hours);
  const priceStatus = raw.status === "exact" || raw.status === "estimated" ? raw.status : "unavailable";
  const tariffConfidence = raw.tariff_confidence === "verified"
    || raw.tariff_confidence === "published_estimate"
    || raw.tariff_confidence === "partial"
    ? raw.tariff_confidence
    : "unknown";
  return {
    total_agorot: total !== null && Number.isInteger(total) && total >= 0 ? total : null,
    status: priceStatus,
    tariff_confidence: tariffConfidence,
    billed_hours: billedHours !== null && billedHours >= 0 ? billedHours : null,
    capped_by_daily_maximum: raw.capped_by_daily_maximum === true,
    unavailable_reason: stringOrNull(raw.unavailable_reason),
    tariff_source: stringOrNull(raw.tariff_source),
    tariff_source_url: stringOrNull(raw.tariff_source_url),
    tariff_verified_at: stringOrNull(raw.tariff_verified_at),
    tariff_observed_at: stringOrNull(raw.tariff_observed_at),
    applied_tariff_rules: stringArray(raw.applied_tariff_rules),
    limitations: stringArray(raw.limitations),
  };
}

/** Cleans a driving or walking leg; a leg without a valid duration is marked unavailable. */
function normalizeLeg(value: unknown): JourneyLeg {
  const raw = record(value) ?? {};
  const duration = finiteNumber(raw.duration_seconds);
  const distance = finiteNumber(raw.distance_meters);
  const geometry = Array.isArray(raw.geometry)
    ? raw.geometry.flatMap((point): CoordV2[] => {
        const coordinates = record(point);
        const lat = finiteNumber(coordinates?.lat);
        const lon = finiteNumber(coordinates?.lon);
        return lat !== null && lon !== null ? [{ lat, lon }] : [];
      })
    : null;
  const validGeometry = Array.isArray(raw.geometry) && geometry && geometry.length === raw.geometry.length
    ? geometry
    : null;
  const validDuration = duration !== null && Number.isInteger(duration) && duration > 0;
  return {
    duration_seconds: validDuration ? duration : null,
    status: raw.status === "exact" && validDuration ? "exact" : "unavailable",
    provider: stringOrNull(raw.provider),
    distance_meters: distance !== null && distance >= 0 ? distance : null,
    calculated_at: stringOrNull(raw.calculated_at),
    geometry: validGeometry,
  };
}

/** Cleans the ranking explanation; missing scores become 0. */
function normalizeRanking(value: unknown): RankingExplanation {
  const raw = record(value) ?? {};
  const numberOrZero = (key: string) => finiteNumber(raw[key]) ?? 0;
  return {
    score: numberOrZero("score"),
    availability_score: numberOrZero("availability_score"),
    price_score: numberOrZero("price_score"),
    drive_score: numberOrZero("drive_score"),
    walk_score: numberOrZero("walk_score"),
    distance_score: numberOrZero("distance_score"),
    reasons: stringArray(raw.reasons),
    missing: stringArray(raw.missing),
    limitations: stringArray(raw.limitations),
  };
}

/** Cleans one recommended lot; returns null when its id, name or coordinates are invalid. */
function normalizeRecommendation(value: unknown): RecommendedLot | null {
  const raw = record(value);
  if (!raw) return null;
  const availability = normalizeEvidence(raw.availability) ?? {
    tier: "UNKNOWN",
    source: "none",
    observed_at: null,
    is_stale: false,
    freshness_minutes: null,
    confidence: 0,
  } satisfies AvailabilityEvidence;
  const lat = finiteNumber(raw.lat);
  const lon = finiteNumber(raw.lon);
  const distance = finiteNumber(raw.distance_m);
  const lotId = stringOrNull(raw.lot_id);
  const name = stringOrNull(raw.name);
  if (
    !lotId || !name || lat === null || lat < -90 || lat > 90
    || lon === null || lon < -180 || lon > 180
    || distance === null || distance < 0
  ) return null;
  return {
    ...raw,
    lot_id: lotId,
    name,
    lat,
    lon,
    address: stringOrNull(raw.address),
    parking_arrival_at: stringOrNull(raw.parking_arrival_at),
    destination_arrival_at: stringOrNull(raw.destination_arrival_at),
    driving: normalizeLeg(raw.driving),
    walking: normalizeLeg(raw.walking),
    price: normalizePrice(raw.price),
    availability,
    current_occupancy: normalizeEvidence(raw.current_occupancy),
    arrival_prediction: normalizePrediction(raw.arrival_prediction),
    distance_m: distance,
    ranking: normalizeRanking(raw.ranking),
  } as RecommendedLot;
}

/**
 * Validates the raw search v2 response from the server and fills safe defaults, so the UI
 * never has to handle malformed data. Invalid lots are dropped.
 */
export function normalizeSearchResponseV2(value: unknown): SearchResponseV2 {
  const raw = record(value) ?? {};
  const recommendations = Array.isArray(raw.recommendations)
    ? raw.recommendations.map(normalizeRecommendation).filter((lot): lot is RecommendedLot => lot !== null)
    : [];
  const unknownPriceAlternatives = Array.isArray(raw.unknown_price_alternatives)
    ? raw.unknown_price_alternatives.map(normalizeRecommendation).filter((lot): lot is RecommendedLot => lot !== null)
    : [];
  return {
    recommendations,
    unknown_price_alternatives: unknownPriceAlternatives,
    total_candidates: finiteNumber(raw.total_candidates) ?? recommendations.length,
    shortlisted: finiteNumber(raw.shortlisted) ?? recommendations.length,
    routing_active: raw.routing_active === true,
    generated_at: stringOrNull(raw.generated_at) ?? "",
    constraint_messages: stringArray(raw.constraint_messages),
    degradation_messages: stringArray(raw.degradation_messages),
  };
}
