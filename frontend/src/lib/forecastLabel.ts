import { he } from "../i18n/he";

/** Returns a user-facing availability label without exposing model probabilities. */
export function forecastLabel(probability: number | null | undefined): string {
  if (probability === null || probability === undefined || !Number.isFinite(probability)) {
    return he.lot.predictionUnavailable;
  }
  if (probability >= 0.8) return he.lot.highAvailability;
  if (probability >= 0.5) return he.lot.mediumAvailability;
  if (probability >= 0.2) return he.lot.almostFull;
  return he.lot.predictedFull;
}
