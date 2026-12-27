import { describe, expect, it } from "vitest";
import type { RecommendedLot } from "../api/services";
import { availabilityTier } from "./availabilityTier";

const none = { tier: "UNKNOWN", source: "none", is_stale: false, freshness_minutes: null, confidence: 0 };
const live = (tier: string) => ({ tier, source: "live", is_stale: false, freshness_minutes: 2, confidence: 1 });

function lot(over: Record<string, unknown>): RecommendedLot {
  return { current_occupancy: none, availability: none, arrival_prediction: { validated_for_production: false, estimate_source: "no_evidence", predicted_status: "UNKNOWN" }, ...over } as unknown as RecommendedLot;
}
const est = (predicted_status: string, estimate_source = "lot_history") => lot({ arrival_prediction: { validated_for_production: false, estimate_source, predicted_status } });

describe("availabilityTier", () => {
  it("ranks a lot with a known available estimate above a lot with no information", () => {
    expect(availabilityTier(est("AVAILABLE"))).toBeLessThan(availabilityTier(lot({})));
  });

  it("ranks synthetic and historical estimates alike", () => {
    expect(availabilityTier(est("AVAILABLE", "synthetic_history"))).toBe(availabilityTier(est("AVAILABLE")));
  });

  it("keeps the order: fresh live available, then estimates, then no information, then full", () => {
    const tiers = [lot({ current_occupancy: live("AVAILABLE") }), est("AVAILABLE"), est("LIMITED"), lot({}), est("FULL"), lot({ current_occupancy: live("FULL") })].map(availabilityTier);
    expect([...tiers].sort((a, b) => a - b)).toEqual(tiers);
  });

  it("ranks an estimated current status like any other estimate", () => {
    const estimatedNow = lot({ current_occupancy: { tier: "AVAILABLE", source: "forecast", is_stale: false, freshness_minutes: null, confidence: 0 } });
    expect(availabilityTier(estimatedNow)).toBe(availabilityTier(est("AVAILABLE")));
    expect(availabilityTier(estimatedNow)).toBeLessThan(availabilityTier(lot({})));
  });

  it("puts a lot with no information after every lot that has an available or limited estimate", () => {
    expect(availabilityTier(lot({}))).toBeGreaterThan(availabilityTier(est("LIMITED")));
  });

  it("does not use an estimate with no evidence", () => {
    expect(availabilityTier(lot({ arrival_prediction: { validated_for_production: false, estimate_source: "no_evidence", predicted_status: "AVAILABLE" } }))).toBe(availabilityTier(lot({})));
  });
});
