import { describe, expect, it } from "vitest";
import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { forecastStatusLabel } from "./forecastStatus";

function lotWith(prediction: Record<string, unknown>): RecommendedLot {
  return { arrival_prediction: { validated_for_production: false, ...prediction } } as unknown as RecommendedLot;
}

describe("forecastStatusLabel", () => {
  it("words a development-only synthetic estimate like any other status", () => {
    expect(forecastStatusLabel(lotWith({ estimate_source: "synthetic_history", predicted_status: "AVAILABLE" }))).toBe("פנוי");
    expect(forecastStatusLabel(lotWith({ estimate_source: "synthetic_history", predicted_status: "LIMITED" }))).toBe("פנוי מעט");
    expect(forecastStatusLabel(lotWith({ estimate_source: "synthetic_history", predicted_status: "FULL" }))).toBe("מלא");
  });

  it("still shows unavailable for an unknown synthetic status", () => {
    expect(forecastStatusLabel(lotWith({ estimate_source: "synthetic_history", predicted_status: "UNKNOWN" }))).toBe(he.lot.predictionUnavailable);
  });

  it("keeps real history unlabelled as an estimate", () => {
    expect(forecastStatusLabel(lotWith({ estimate_source: "lot_history", predicted_status: "FULL" }))).toBe("מלא");
  });

  it("still shows unavailable when there is no evidence", () => {
    expect(forecastStatusLabel(lotWith({ estimate_source: "no_evidence", predicted_status: "UNKNOWN" }))).toBe(he.lot.predictionUnavailable);
  });
});
