import { describe, expect, it } from "vitest";
import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { forecastStatusLabel } from "./forecastStatus";

function lotWith(prediction: Record<string, unknown>): RecommendedLot {
  return { arrival_prediction: { validated_for_production: false, ...prediction } } as unknown as RecommendedLot;
}

describe("forecastStatusLabel", () => {
  it("labels a synthetic development estimate as an estimate, never as an observation", () => {
    const label = forecastStatusLabel(lotWith({ estimate_source: "synthetic_history", predicted_status: "AVAILABLE" }));
    expect(label).toBe(he.lot.syntheticEstimate("פנוי"));
    expect(label).not.toBe("פנוי");
  });

  it("keeps real history unlabelled as an estimate", () => {
    expect(forecastStatusLabel(lotWith({ estimate_source: "lot_history", predicted_status: "FULL" }))).toBe("מלא");
  });

  it("still shows unavailable when there is no evidence", () => {
    expect(forecastStatusLabel(lotWith({ estimate_source: "no_evidence", predicted_status: "UNKNOWN" }))).toBe(he.lot.predictionUnavailable);
  });
});
