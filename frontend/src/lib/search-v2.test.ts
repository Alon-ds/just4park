import { describe, expect, it } from "vitest";
import { normalizeSearchResponseV2 } from "./search-v2";

const lotLocation = { lot_id: "lot-1", name: "Test lot", lat: 32.08, lon: 34.78, distance_m: 100 };

describe("normalizeSearchResponseV2", () => {
  it("normalizes backend occupancy status and defaults missing optional arrays", () => {
    const normalized = normalizeSearchResponseV2({
      recommendations: [{
        ...lotLocation,
        lot_id: "lot-1",
        availability: { tier: "AVAILABLE", source: "live", confidence: 1 },
        current_occupancy: {
          status: "AVAILABLE", source: "live", confidence: 1, is_stale: false,
        },
        arrival_prediction: null,
        price: { limitations: null, applied_tariff_rules: null },
        ranking: { reasons: null, missing: null, limitations: null },
      }],
    });

    expect(normalized.recommendations[0].current_occupancy).toMatchObject({
      tier: "AVAILABLE", source: "live", confidence: 1,
    });
    expect(normalized.recommendations[0].arrival_prediction).toBeNull();
    expect(normalized.recommendations[0].price.limitations).toEqual([]);
    expect(normalized.recommendations[0].price.applied_tariff_rules).toEqual([]);
    expect(normalized.recommendations[0].ranking).toMatchObject({
      reasons: [], missing: [], limitations: [],
    });
    expect(normalized.unknown_price_alternatives).toEqual([]);
    expect(normalized.degradation_messages).toEqual([]);
    expect(normalized.constraint_messages).toEqual([]);
  });

  it("preserves a real zero probability while defaulting missing prediction detail", () => {
    const normalized = normalizeSearchResponseV2({
      recommendations: [{
        ...lotLocation,
        arrival_prediction: {
          availability_probability: 0,
          validated_for_production: false,
        },
      }],
    });
    const prediction = normalized.recommendations[0].arrival_prediction;

    expect(prediction?.availability_probability).toBe(0);
    expect(prediction?.validated_for_production).toBe(false);
    expect(prediction?.contributing_factors).toEqual([]);
    expect(prediction?.limitations).toEqual([]);

    const validatedZero = normalizeSearchResponseV2({
      recommendations: [{
        ...lotLocation,
        arrival_prediction: {
          availability_probability: 0,
          predicted_status: "FULL",
          validated_for_production: true,
        },
      }],
    }).recommendations[0].arrival_prediction;
    expect(validatedZero?.availability_probability).toBe(0);
    expect(validatedZero?.validated_for_production).toBe(true);
  });

  it("accepts the legacy tier shape as well as the backend status shape", () => {
    const normalized = normalizeSearchResponseV2({
      recommendations: [{
        ...lotLocation,
        availability: { tier: "UNKNOWN", source: "none", confidence: 0 },
        current_occupancy: { tier: "FULL", source: "live", confidence: 0.9 },
      }],
    });

    expect(normalized.recommendations[0].current_occupancy?.tier).toBe("FULL");
  });

  it("does not invent live occupancy when current evidence is absent", () => {
    const normalized = normalizeSearchResponseV2({
      recommendations: [{
        ...lotLocation,
        current_occupancy: null,
        arrival_prediction: undefined,
      }],
    });

    expect(normalized.recommendations[0].current_occupancy).toBeNull();
    expect(normalized.recommendations[0].arrival_prediction).toBeNull();
  });

  it("drops malformed lots instead of inventing a map location", () => {
    const normalized = normalizeSearchResponseV2({
      recommendations: [{ lot_id: "lot-without-location", name: "Unknown location" }],
    });

    expect(normalized.recommendations).toEqual([]);
  });
});
