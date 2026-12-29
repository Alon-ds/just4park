import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { forecastLabel } from "./forecastLabel";

/** Hebrew wording for a categorical status when no validated probability exists. */
const fallbackLabels: Record<string, string> = {
  AVAILABLE: "פנוי",
  LIMITED: "פנוי מעט",
  FULL: "מלא",
  CLOSED: "סגור",
  UNKNOWN: he.lot.predictionUnavailable,
};

/**
 * Keeps forecast wording consistent between the lot card and comparison table.
 * A probability is shown only when validated for production; otherwise the status estimate
 * is used, and "unavailable" when there is no evidence.
 */
export function forecastStatusLabel(lot: RecommendedLot): string {
  const prediction = lot.arrival_prediction;
  const probability = prediction?.availability_probability;
  const showProbability = prediction?.validated_for_production === true
    && probability !== null
    && probability !== undefined;

  if (showProbability) return forecastLabel(probability);
  if (prediction?.estimate_source && prediction.estimate_source !== "no_evidence") {
    return fallbackLabels[prediction.predicted_status] ?? he.lot.predictionUnavailable;
  }
  return he.lot.predictionUnavailable;
}
