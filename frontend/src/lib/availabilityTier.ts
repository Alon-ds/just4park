import type { RecommendedLot } from "../api/services";

/**
 * Sort rank for "expected availability" (lower is better).
 * Validated probability and fresh live counts come first, then categorical estimates
 * (history, persistence), then lots about which nothing is known, then known-full lots.
 */
export function availabilityTier(lot: RecommendedLot): number {
  const prediction = lot.arrival_prediction;
  const p = prediction?.validated_for_production ? prediction.availability_probability : null;
  if (p !== null && p !== undefined && Number.isFinite(p)) return p > 0.5 ? 0 : p < 0.5 ? 5 : 3;
  const current = lot.current_occupancy ?? lot.availability;
  const freshLive = current.source === "live"
    && !current.is_stale
    && current.confidence > 0
    && current.freshness_minutes !== null
    && Number.isFinite(current.freshness_minutes)
    && current.freshness_minutes >= 0
    && current.freshness_minutes <= 10;
  if (freshLive && current.tier === "AVAILABLE") return 1;
  if (freshLive && current.tier === "LIMITED") return 2;
  if (freshLive && current.tier === "FULL") return 6;
  if (current.source === "forecast") {
    if (current.tier === "AVAILABLE") return 2.5;
    if (current.tier === "LIMITED") return 3.5;
    if (current.tier === "FULL") return 5;
  }
  if (prediction?.estimate_source && prediction.estimate_source !== "no_evidence") {
    if (prediction.predicted_status === "AVAILABLE") return 2.5;
    if (prediction.predicted_status === "LIMITED") return 3.5;
    if (prediction.predicted_status === "FULL") return 5;
  }
  if (current.tier === "CLOSED") return 7;
  return 4;
}
