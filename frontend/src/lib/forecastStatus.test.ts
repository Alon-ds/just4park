import { describe, expect, it } from "vitest";
import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { forecastStatusLabel } from "./forecastStatus";

function lotWith(prediction: Record<string, unknown>): RecommendedLot {
  return { arrival_prediction: { validated_for_production: false, ...prediction } } as unknown as RecommendedLot;
}

describe("forecastStatusLabel", () => {
  it.each([
    ["AVAILABLE", "הערכה: סיכוי גבוה לחניה פנויה"],
    ["LIMITED", "הערכה: סיכוי בינוני לחניה פנויה"],
    ["FULL", "הערכה: סיכוי נמוך לחניה פנויה"],
  ])("words a synthetic %s estimate as a chance, always marked as an estimate", (status, expected) => {
    const label = forecastStatusLabel(lotWith({ estimate_source: "synthetic_history", predicted_status: status }));
    expect(label).toBe(expected);
    expect(label).toContain("הערכה");
  });

  it("never turns an unknown synthetic status into a chance", () => {
    expect(forecastStatusLabel(lotWith({ estimate_source: "synthetic_history", predicted_status: "UNKNOWN" }))).toBe(he.lot.predictionUnavailable);
  });

  it("keeps real history unlabelled as an estimate", () => {
    expect(forecastStatusLabel(lotWith({ estimate_source: "lot_history", predicted_status: "FULL" }))).toBe("מלא");
  });

  it("still shows unavailable when there is no evidence", () => {
    expect(forecastStatusLabel(lotWith({ estimate_source: "no_evidence", predicted_status: "UNKNOWN" }))).toBe(he.lot.predictionUnavailable);
  });
});
