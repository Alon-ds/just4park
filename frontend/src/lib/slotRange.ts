import type { CalendarDay, Slot } from "../types";

/** Longest booking range, in days. */
export const MAX_RANGE_DAYS = 365;
/** Number of days billed at the monthly price. */
const MONTH_DAYS = 30;

/** ISO date (YYYY-MM-DD) plus ``offset`` days, computed at UTC noon so DST never shifts it. */
export function addIsoDays(iso: string, offset: number): string {
  const date = new Date(`${iso}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
}

/** Number of days from `start` to `end` (both ISO dates). */
export function daysBetween(start: string, end: string): number {
  return Math.round((Date.parse(`${end}T12:00:00Z`) - Date.parse(`${start}T12:00:00Z`)) / 86_400_000);
}

/** First date after ``start`` whose slot is not free (missing dates count as unavailable). */
export function firstBlockedAfter(days: CalendarDay[], slot: Slot, start: string): string | null {
  const byDate = new Map(days.map((d) => [d.date, d]));
  const last = days.at(-1)?.date;
  if (!last) return null;
  for (let date = addIsoDays(start, 1); date <= last; date = addIsoDays(date, 1)) {
    if (byDate.get(date)?.[slot] !== "free") return date;
  }
  return null;
}

/** Whether ``candidate`` can end a range that starts on ``start``. */
export function selectableEnd(days: CalendarDay[], slot: Slot, start: string, candidate: string): boolean {
  if (candidate < start) return false;
  if (daysBetween(start, candidate) + 1 > MAX_RANGE_DAYS) return false;
  const blocked = firstBlockedAfter(days, slot, start);
  return blocked === null || candidate < blocked;
}

/** Client-side estimate mirroring the server's range_total; the server's figure is final. */
export function rangeTotal(days: CalendarDay[], slot: Slot, start: string, end: string, monthlyPrice: number | null): number {
  const priceKey = slot === "day" ? "day_price" : "night_price";
  const prices = days
    .filter((d) => d.date >= start && d.date <= end)
    .map((d) => Number(d[priceKey] ?? 0));
  const sum = prices.reduce((a, b) => a + b, 0);
  if (monthlyPrice === null) return sum;
  const full = Math.floor(prices.length / MONTH_DAYS);
  if (!full) return sum;
  const rest = prices.slice(full * MONTH_DAYS).reduce((a, b) => a + b, 0);
  return Math.min(sum, full * monthlyPrice + rest);
}
