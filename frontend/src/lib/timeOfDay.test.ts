import { describe, expect, it } from "vitest";
import { arrivalFromTime, departureFromTime, isNextDay, toTimeValue } from "./timeOfDay";

describe("toTimeValue", () => {
  it("keeps only the hour and minutes", () => {
    expect(toTimeValue("2026-12-23T22:05")).toBe("22:05");
    expect(toTimeValue("")).toBe("");
  });
});

describe("departureFromTime", () => {
  const now = new Date("2026-12-23T20:05:40Z"); // 22:05:40 in Jerusalem

  it("uses today for a time that is still ahead", () => {
    expect(departureFromTime("23:30", now)).toBe("2026-12-23T23:30");
  });
  it("keeps the current and the just-passed minute today", () => {
    expect(departureFromTime("22:05", now)).toBe("2026-12-23T22:05");
    expect(departureFromTime("22:05", new Date("2026-12-23T20:06:00Z"))).toBe("2026-12-23T22:05");
  });
  it("uses tomorrow once the time has passed", () => {
    expect(departureFromTime("22:04", now)).toBe("2026-12-24T22:04");
    expect(departureFromTime("08:30", now)).toBe("2026-12-24T08:30");
  });
  it("takes today from the Jerusalem date, not the UTC date", () => {
    expect(departureFromTime("06:00", new Date("2026-12-23T23:00:00Z"))).toBe("2026-12-24T06:00");
  });
  it("crosses month and year ends", () => {
    expect(departureFromTime("08:00", new Date("2026-12-31T20:00:00Z"))).toBe("2027-01-01T08:00");
  });
  it("crosses the clock change without losing the hour", () => {
    // Israel moves to summer time on 2026-03-27 at 02:00.
    expect(departureFromTime("08:00", new Date("2026-03-26T20:00:00Z"))).toBe("2026-03-27T08:00");
  });
});

describe("arrivalFromTime", () => {
  it("stays on the departure day at or after the departure time", () => {
    expect(arrivalFromTime("22:40", "2026-12-23T22:05")).toBe("2026-12-23T22:40");
    expect(arrivalFromTime("22:05", "2026-12-23T22:05")).toBe("2026-12-23T22:05");
  });
  it("moves to the next day when the time is earlier than the departure", () => {
    expect(arrivalFromTime("00:20", "2026-12-23T23:50")).toBe("2026-12-24T00:20");
    expect(arrivalFromTime("00:20", "2026-12-31T23:50")).toBe("2027-01-01T00:20");
  });
  it("passes an emptied field through", () => {
    expect(arrivalFromTime("", "2026-12-23T23:50")).toBe("");
  });
});

describe("isNextDay", () => {
  it("compares calendar days, not elapsed hours", () => {
    expect(isNextDay("2026-12-24T00:10", "2026-12-23T23:50")).toBe(true);
    expect(isNextDay("2026-12-23T23:50", "2026-12-23T00:10")).toBe(false);
    expect(isNextDay("2026-12-25T00:10", "2026-12-23T23:50")).toBe(false);
    expect(isNextDay("2027-01-01T08:00", "2026-12-31T08:00")).toBe(true);
    expect(isNextDay("", "2026-12-31T08:00")).toBe(false);
  });
});
