import { he } from "../i18n/he";

/** Returns a user-facing availability label without exposing model probabilities. */
export function forecastLabel(probability: number | null | undefined): string {
  if (
    probability === null ||
    probability === undefined ||
    !Number.isFinite(probability) ||
    probability < 0 ||
    probability > 1
  ) {
    return he.lot.predictionUnavailable;
  }
  if (probability === 0) return he.lot.predictedFull;
  if (probability < 0.1) return he.lot.almostFull;
  if (probability < 0.35) return he.lot.lowAvailability;
  if (probability < 0.7) return he.lot.mediumAvailability;
  return he.lot.highAvailability;
}
