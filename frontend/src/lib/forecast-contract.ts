/** Request for a forecast: which lot and when the driver plans to arrive. */
export interface ForecastRequest {
  lotId: string;
  arrivalAt: string; // ISO-8601 UTC
}

/** How much to trust a forecast, based on how much history supports it. */
export type ForecastReliability = "high" | "medium" | "low" | "insufficient_data";

/** A forecast for one lot at one arrival time, with its reliability and evidence. */
export interface ForecastResult {
  lotId: string;
  arrivalAt: string;
  /** When the forecast was produced (ISO-8601 UTC). */
  issuedAt: string;
  predictedStatus: "AVAILABLE" | "LIMITED" | "FULL" | "UNKNOWN";
  availabilityProbability: number | null; // null if categorical-only
  /** Lower and upper bound of the probability, or null when not available. */
  predictionInterval: [number, number] | null;
  reliability: ForecastReliability;
  /** Version of the model that produced the forecast. */
  modelVersion: string;
  /** How many past observations support the forecast. */
  evidenceVolume: number;
  /** Human-readable factors that influenced the forecast. */
  contributingFactors: string[];
}
