import type { RecommendedLot } from "../types";

/** Hourly price in shekels, only when the price is trustworthy and the billed time is known. */
export function hourlyShekels(lot: RecommendedLot): number | null {
  const { total_agorot, status, tariff_confidence, billed_hours } = lot.price;
  if (total_agorot === null || !billed_hours || billed_hours <= 0) return null;
  const trusted =
    (status === "exact" && tariff_confidence === "verified") ||
    (status === "estimated" && tariff_confidence === "published_estimate");
  return trusted ? total_agorot / 100 / billed_hours : null;
}

export interface BudgetSummary {
  within: number;
  total: number;
  unknown: number;
}

/** Counts lots within a spoken budget. Lots with an unknown price are never counted as within it. */
export function summarizeBudget(lots: RecommendedLot[], maxPerHour: number): BudgetSummary {
  let within = 0;
  let unknown = 0;
  for (const lot of lots) {
    const h = hourlyShekels(lot);
    if (h === null) unknown += 1;
    else if (h <= maxPerHour) within += 1;
  }
  return { within, total: lots.length, unknown };
}
