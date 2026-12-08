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
    [0.01, he.lot.almostFull],
    [0.099, he.lot.almostFull],
    [0.1, he.lot.lowAvailability],
    [0.34, he.lot.lowAvailability],
    [0.35, he.lot.mediumAvailability],
    [0.69, he.lot.mediumAvailability],
    [0.7, he.lot.highAvailability],
    [1, he.lot.highAvailability],
  ])("labels probability %s without exposing it", (probability, expected) => {
    expect(forecastLabel(probability)).toBe(expected);
    expect(forecastLabel(probability)).not.toMatch(/\d+%/);
  });
});
