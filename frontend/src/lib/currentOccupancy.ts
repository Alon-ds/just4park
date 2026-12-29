import { he } from "../i18n/he";
import type { LotStatus } from "../types";

/**
 * Hebrew label for how full a lot is right now. Returns "unknown" when the reading is
 * stale or does not come from a live or forecast source.
 */
export function currentOccupancyLabel(
  status: LotStatus,
  source: string = "live",
  isStale: boolean = false,
): string {
  // "forecast" is the history-based estimate for right now, used when no live reading exists.
  if ((source !== "live" && source !== "forecast") || isStale) return he.lot.currentStatusUnknown;
  switch (status) {
    case "AVAILABLE": return "פנוי";
    case "LIMITED": return "פנוי מעט";
    case "FULL": return "כמעט מלא";
    case "CLOSED": return he.status.CLOSED;
    default: return he.lot.currentStatusUnknown;
  }
}

/** Formats the time of a reading in Israel time, or null if the value is missing or invalid. */
export function formatObservationTime(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (!Number.isFinite(date.getTime())) return null;
  return new Intl.DateTimeFormat("he-IL", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Jerusalem",
  }).format(date);
}
