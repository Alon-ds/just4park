import { describe, expect, it } from "vitest";
import type { Routine } from "../types";
import { routineDestinationName, todaySuggestion } from "./suggestion";
import { jerusalemWeekday } from "./time";

function routine(over: Partial<Routine>): Routine {
  return {
    id: "r1",
    user_id: "u1",
    label: "",
    destination_lat: 32.0853,
    destination_lon: 34.7818,
    day_of_week: 0,
    departure_time: "08:30",
    city: "tel_aviv",
    enabled: true,
    origin_lat: null,
    origin_lon: null,
    days_of_week: null,
    duration_minutes: null,
    max_budget_agorot: null,
    radius_m: null,
    parking_kind: null,
    ...over,
  };
}

// Sunday 2026-11-29 06:00 UTC = 08:00 in Jerusalem (UTC+2).
const SUNDAY_0800 = new Date("2026-11-29T06:00:00Z");

describe("jerusalemWeekday", () => {
  it("uses Sunday = 0 in Jerusalem time", () => {
    expect(jerusalemWeekday(SUNDAY_0800)).toBe(0);
    // Saturday 22:30 UTC is already Sunday 00:30 in Jerusalem.
    expect(jerusalemWeekday(new Date("2026-11-28T22:30:00Z"))).toBe(0);
    expect(jerusalemWeekday(new Date("2026-12-02T10:00:00Z"))).toBe(3);
  });
});

describe("todaySuggestion", () => {
  it("suggests a routine for today that departs later", () => {
    const s = todaySuggestion([routine({})], SUNDAY_0800);
    expect(s?.time).toBe("08:30");
    expect(s?.when).toBe("2026-11-29T08:30");
  });

  it("ignores a departure already in the past", () => {
    expect(todaySuggestion([routine({ departure_time: "07:59" })], SUNDAY_0800)).toBeNull();
    expect(todaySuggestion([routine({ departure_time: "08:00" })], SUNDAY_0800)).toBeNull();
  });

  it("ignores other weekdays", () => {
    expect(todaySuggestion([routine({ day_of_week: 3 })], SUNDAY_0800)).toBeNull();
  });

  it("uses the Jerusalem date, not UTC, around midnight", () => {
    const lateSaturdayUtc = new Date("2026-11-28T22:30:00Z"); // Sunday 00:30 local
    const s = todaySuggestion([routine({ departure_time: "01:30" })], lateSaturdayUtc);
    expect(s?.when).toBe("2026-11-29T01:30");
  });

  it("ignores routines more than 2 hours away", () => {
    expect(todaySuggestion([routine({ departure_time: "18:00" })], SUNDAY_0800)).toBeNull();
  });

  it("picks the earliest upcoming routine", () => {
    const s = todaySuggestion(
      [routine({ id: "b", departure_time: "09:30" }), routine({ id: "a", departure_time: "09:00" })],
      SUNDAY_0800,
    );
    expect(s?.routine.id).toBe("a");
  });

  it("supports cross-midnight suggestion", () => {
    // Saturday 23:30 local — a Sunday routine at 00:15 is 45 min away
    const satNight = new Date("2026-11-28T21:30:00Z"); // 23:30 Jerusalem
    const s = todaySuggestion(
      [routine({ day_of_week: 0, departure_time: "00:15" })],
      satNight,
    );
    expect(s).not.toBeNull();
    expect(s?.time).toBe("00:15");
    expect(s?.when).toBe("2026-11-29T00:15");
  });

  it("does not suggest cross-midnight when >2h away", () => {
    const satNight = new Date("2026-11-28T19:30:00Z"); // 21:30 Jerusalem
    const s = todaySuggestion(
      [routine({ day_of_week: 0, departure_time: "00:15" })],
      satNight,
    );
    expect(s).toBeNull();
  });

  it("returns null without routines", () => {
    expect(todaySuggestion([], SUNDAY_0800)).toBeNull();
  });
});

describe("routineDestinationName", () => {
  it("prefers the label, then a matching place, then a generic name", () => {
    expect(routineDestinationName(routine({ label: "\u05e2\u05d1\u05d5\u05d3\u05d4" }))).toBe("\u05dc\u05e2\u05d1\u05d5\u05d3\u05d4");
    expect(routineDestinationName(routine({ destination_lat: 32.0777, destination_lon: 34.7745 }))).toBe(
      "\u05dc\u05db\u05d9\u05db\u05e8 \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3",
    );
    expect(routineDestinationName(routine({}))).toBe("\u05dc\u05d9\u05e2\u05d3 \u05d4\u05e9\u05de\u05d5\u05e8");
  });
});

describe("todaySuggestion eligibility and ordering", () => {
  it("never suggests a disabled routine", () => {
    expect(todaySuggestion([routine({ enabled: false })], SUNDAY_0800)).toBeNull();
  });

  it("breaks ties by routine id, whatever the input order", () => {
    const a = routine({ id: "a" });
    const z = routine({ id: "z" });
    expect(todaySuggestion([z, a], SUNDAY_0800)?.routine.id).toBe("a");
    expect(todaySuggestion([a, z], SUNDAY_0800)?.routine.id).toBe("a");
  });
});

// Israel 2026 fall back: Sunday 2026-10-25 02:00 -> 01:00.
// Israel 2027 spring forward: Friday 2027-03-26 02:00 -> 03:00.
describe("todaySuggestion across daylight-saving changes", () => {
  it("dates a cross-midnight routine on the next calendar day before spring forward", () => {
    const thursday2330 = new Date("2027-03-25T21:30:00Z");
    const s = todaySuggestion([routine({ day_of_week: 5, departure_time: "00:15" })], thursday2330);
    expect(s?.when).toBe("2027-03-26T00:15");
  });

  it("counts the two-hour window in elapsed time when clocks jump forward", () => {
    const friday0100 = new Date("2027-03-25T23:00:00Z"); // 03:30 is 90 minutes away
    const s = todaySuggestion([routine({ day_of_week: 5, departure_time: "03:30" })], friday0100);
    expect(s?.time).toBe("03:30");
  });

  it("counts the two-hour window in elapsed time when clocks fall back", () => {
    const sunday0030 = new Date("2026-10-24T21:30:00Z"); // 02:30 is 3 hours away
    expect(todaySuggestion([routine({ departure_time: "02:30" })], sunday0030)).toBeNull();
  });
});
