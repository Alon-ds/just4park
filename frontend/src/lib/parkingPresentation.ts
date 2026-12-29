import type { RecommendedLot } from "../api/services";
import { he } from "../i18n/he";

/**
 * Full price text for a lot: "unknown" when the price is missing or not trustworthy, "free"
 * only for a verified zero, and "estimated" wording (with the provider) for estimates.
 */
export function formatParkingPrice(lot: RecommendedLot): string {
  const { total_agorot, status, tariff_confidence, tariff_source, applied_tariff_rules } = lot.price;
  if (total_agorot === null || (status === "exact" && tariff_confidence !== "verified") || (status === "estimated" && tariff_confidence !== "published_estimate")) {
    return he.lot.unknownCost;
  }
  if (total_agorot === 0 && status === "exact" && tariff_confidence === "verified") return he.lot.freeCost;
  const amount = total_agorot === 0 ? "0" : (total_agorot / 100).toFixed(2);
  const prefix = status === "estimated" ? "כ־" : "";
  const provider = tariff_source?.includes("פנגו") ? " · פנגו" : "";
  const average = applied_tariff_rules.some((rule) => rule.toLowerCase().includes("average"));
  if (status === "estimated" && lot.is_demo) {
    return `${he.lot.demoCost}: ${prefix}${amount} ${he.common.shekel}`;
  }
  if (status === "estimated") {
    return `${average ? "מחיר משוער לפי ממוצע" : he.lot.estimatedCost}: ${prefix}${amount} ${he.common.shekel}${provider}`;
  }
  return `${he.common.shekel}${amount}`;
}

/** Short price for card headers: "24 ₪", "כ־24 ₪", "כ־24 ₪ · פנגו" or the unknown label.
 * Uses the same validity rules as formatParkingPrice; never shows a missing price as free. */
export function formatParkingPriceShort(lot: RecommendedLot): string {
  const { total_agorot, status, tariff_confidence, tariff_source } = lot.price;
  if (total_agorot === null || (status === "exact" && tariff_confidence !== "verified") || (status === "estimated" && tariff_confidence !== "published_estimate")) {
    return he.lot.unknownCost;
  }
  if (total_agorot === 0 && status === "exact" && tariff_confidence === "verified") return he.lot.freeCost;
  const shekels = total_agorot / 100;
  const amount = Number.isInteger(shekels) ? String(shekels) : shekels.toFixed(2);
  const prefix = status === "estimated" ? "כ־" : "";
  const provider = status === "estimated" && tariff_source?.includes("פנגו") ? " · פנגו" : "";
  return `${prefix}${amount} ${he.common.shekel}${provider}`;
}

/** Rounds a trip time in seconds to minutes (at least 1), or says the route is unavailable. */
export function compactMinutes(seconds: number | null): string {
  if (seconds === null) return he.lot.routeUnavailable;
  return he.lot.minutes(Math.max(1, Math.round(seconds / 60)));
}
