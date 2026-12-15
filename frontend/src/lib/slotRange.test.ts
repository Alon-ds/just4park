import { describe, expect, it } from "vitest";
import type { CalendarDay } from "../types";
import { addIsoDays, firstBlockedAfter, rangeTotal, selectableEnd } from "./slotRange";

function day(date: string, dayState: CalendarDay["day"] = "free", night: CalendarDay["night"] = "free"): CalendarDay {
  return { date, day: dayState, night, day_price: dayState === "free" ? "40" : null, night_price: night === "free" ? "25" : null };
}

const days: CalendarDay[] = [
  day("2027-01-01"), day("2027-01-02"), day("2027-01-03"),
  day("2027-01-04", "booked"), day("2027-01-05"),
];

describe("slotRange", () => {
  it("finds the first unavailable date after a start", () => {
    expect(firstBlockedAfter(days, "day", "2027-01-01")).toBe("2027-01-04");
    expect(firstBlockedAfter(days, "night", "2027-01-01")).toBeNull();
  });

  it("allows an end on the day before a booked date and blocks one that crosses it", () => {
    expect(selectableEnd(days, "day", "2027-01-01", "2027-01-03")).toBe(true);
    expect(selectableEnd(days, "day", "2027-01-01", "2027-01-04")).toBe(false);
    expect(selectableEnd(days, "day", "2027-01-01", "2027-01-05")).toBe(false);
  });

  it("rejects an end before the start", () => {
    expect(selectableEnd(days, "day", "2027-01-03", "2027-01-02")).toBe(false);
  });

  it("rejects ranges longer than 365 days", () => {
    const year = Array.from({ length: 366 }, (_, i) => day(addIsoDays("2027-01-01", i)));
    expect(selectableEnd(year, "day", "2027-01-01", addIsoDays("2027-01-01", 364))).toBe(true);
    expect(selectableEnd(year, "day", "2027-01-01", addIsoDays("2027-01-01", 365))).toBe(false);
  });

  it("totals slot prices and applies the monthly price per full 30 days when cheaper", () => {
    const month = Array.from({ length: 31 }, (_, i) => day(addIsoDays("2027-01-01", i)));
    expect(rangeTotal(month, "day", "2027-01-01", "2027-01-07", null)).toBe(280);
    expect(rangeTotal(month, "day", "2027-01-01", "2027-01-31", 900)).toBe(940);
  });
});
