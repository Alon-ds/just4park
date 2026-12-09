import { describe, expect, it } from "vitest";
import { he } from "../i18n/he";
import { forecastLabel } from "./forecastLabel";

describe("forecastLabel", () => {
  it("keeps a numeric zero distinct from an unavailable forecast", () => {
    expect(forecastLabel(0)).toBe(he.lot.predictedFull);
    expect(forecastLabel(null)).toBe(he.lot.predictionUnavailable);
    expect(forecastLabel(undefined)).toBe(he.lot.predictionUnavailable);
  });

  it.each([
    [0.01, he.lot.predictedFull],
    [0.199, he.lot.predictedFull],
    [0.2, he.lot.almostFull],
    [0.499, he.lot.almostFull],
    [0.5, he.lot.mediumAvailability],
    [0.799, he.lot.mediumAvailability],
    [0.8, he.lot.highAvailability],
    [1, he.lot.highAvailability],
  ])("labels probability %s without exposing it", (probability, expected) => {
    expect(forecastLabel(probability)).toBe(expected);
    expect(forecastLabel(probability)).not.toMatch(/\d+%/);
  });
});
