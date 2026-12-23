import { describe, expect, it } from "vitest";
import type { RecommendedLot } from "../types";
import { hourlyShekels, summarizeBudget } from "./voiceBudget";

const lot = (total: number | null, hours: number | null, status = "exact", conf = "verified") =>
  ({ price: { total_agorot: total, billed_hours: hours, status, tariff_confidence: conf } }) as unknown as RecommendedLot;

describe("voiceBudget", () => {
  it("computes the hourly price of a verified tariff", () => expect(hourlyShekels(lot(2400, 2))).toBe(12));
  it("ignores unknown or untrusted prices", () => {
    expect(hourlyShekels(lot(null, 2))).toBeNull();
    expect(hourlyShekels(lot(2400, null))).toBeNull();
    expect(hourlyShekels(lot(2400, 2, "exact", "unknown"))).toBeNull();
  });
  it("never counts unknown prices as within budget", () => {
    expect(summarizeBudget([lot(1000, 2), lot(4000, 2), lot(null, 2)], 10)).toEqual({ within: 1, total: 3, unknown: 1 });
  });
});
