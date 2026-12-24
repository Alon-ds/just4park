import { describe, expect, it } from "vitest";
import { spokenArrival } from "./voiceArrival";

// 22:05 in Jerusalem.
const now = new Date("2026-12-23T20:05:00Z");

describe("spokenArrival", () => {
  it.each([
    ["later today", "2026-12-23T23:30:00+02:00", "2026-12-23T23:30"],
    ["tomorrow morning", "2026-12-24T08:00:00+02:00", "2026-12-24T08:00"],
    ["another offset", "2026-12-24T06:00:00Z", "2026-12-24T08:00"],
    ["no offset, so Israel time", "2026-12-24T08:00:00", "2026-12-24T08:00"],
  ])("can be shown as an hour: %s", (_why, iso, arrivalAt) => {
    expect(spokenArrival(iso, now)).toEqual({ kind: "at", arrivalAt });
  });

  it.each([
    ["tomorrow at an hour that is still to come today", "2026-12-24T23:00:00+02:00"],
    ["the day after tomorrow", "2026-12-25T08:00:00+02:00"],
    ["the past", "2026-12-23T20:00:00+02:00"],
    ["a year that was made up", "2025-01-15T08:00:00+02:00"],
    ["not a time", "soon"],
  ])("cannot be shown as an hour: %s", (_why, iso) => {
    expect(spokenArrival(iso, now)).toEqual({ kind: "unsupported" });
  });

  it("is simply now when it is within a few minutes", () => {
    expect(spokenArrival("2026-12-23T22:00:00+02:00", now)).toEqual({ kind: "now" });
    expect(spokenArrival("2026-12-23T22:10:00+02:00", now)).toEqual({ kind: "now" });
  });
});
