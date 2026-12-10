import { describe, expect, it } from "vitest";
import { bookingCreatedAtLabel, compareBookingActivity } from "./bookingActivity";

describe("booking activity timestamps", () => {
  it("sorts known timestamps first and keeps unknown timestamps last", () => {
    const unknownB = { id: "b", created_at: null };
    const old = { id: "old", created_at: "2026-01-01T00:00:00Z" };
    const recent = { id: "recent", created_at: "2026-02-01T00:00:00Z" };
    const unknownA = { id: "a", created_at: undefined };

    expect([unknownB, old, recent, unknownA].sort((a, b) => compareBookingActivity(a, b, true)))
      .toEqual([recent, old, unknownA, unknownB]);
    expect([unknownB, recent, old, unknownA].sort((a, b) => compareBookingActivity(a, b, false)))
      .toEqual([old, recent, unknownA, unknownB]);
  });

  it("uses stable ID tie-breaking and never substitutes a booking start time", () => {
    expect(compareBookingActivity(
      { id: "b", created_at: "2026-01-01T00:00:00Z" },
      { id: "a", created_at: "2026-01-01T00:00:00Z" },
      true,
    )).toBeGreaterThan(0);
    expect(bookingCreatedAtLabel({ id: "unknown", created_at: null }, value => value))
      .toBe("מועד היצירה לא ידוע");
  });
});
