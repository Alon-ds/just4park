/** A named range of walking distance, used for labels. */
export type WalkingDistanceCategory = "veryClose" | "short" | "medium" | "long" | "far" | "unavailable";

/** Upper bound in metres of each category; above `longMaxM` is "far". */
export const WALKING_DISTANCE_THRESHOLDS = {
  veryCloseMaxM: 250,
  shortMaxM: 500,
  mediumMaxM: 800,
  longMaxM: 1200,
} as const;

/** Puts a walking distance in metres into a category; missing or invalid values are "unavailable". */
export function walkingDistanceCategory(meters: number | null | undefined): WalkingDistanceCategory {
  if (meters == null || !Number.isFinite(meters) || meters < 0) return "unavailable";
  if (meters <= WALKING_DISTANCE_THRESHOLDS.veryCloseMaxM) return "veryClose";
  if (meters <= WALKING_DISTANCE_THRESHOLDS.shortMaxM) return "short";
  if (meters <= WALKING_DISTANCE_THRESHOLDS.mediumMaxM) return "medium";
  if (meters <= WALKING_DISTANCE_THRESHOLDS.longMaxM) return "long";
  return "far";
}
