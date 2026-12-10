import { describe, expect, it } from "vitest";
import type { AvailabilityWindow } from "../types";
import { addAvailabilityWindow, generateWeeklyWindows, removeAvailabilityRange } from "./hostAvailability";

const window: AvailabilityWindow = { id: "w1", start_at: "2030-01-01T06:00:00Z", end_at: "2030-01-01T18:00:00Z", package_type: "hourly", price: "12.00" };

describe("host availability updates", () => {
  it("splits an open interval around a half-open blocked range", () => {
    expect(removeAvailabilityRange([window], "2030-01-01T10:00:00Z", "2030-01-01T12:00:00Z")).toEqual([
      { start_at: window.start_at, end_at: "2030-01-01T10:00:00.000Z", package_type: "hourly", price: 12 },
      { start_at: "2030-01-01T12:00:00.000Z", end_at: window.end_at, package_type: "hourly", price: 12 },
    ]);
  });

  it("replaces overlapping price windows only for the same package", () => {
    const daily = { ...window, id: "daily", package_type: "daily" as const };
    const next = { start_at: "2030-01-01T10:00:00Z", end_at: "2030-01-01T12:00:00Z", package_type: "hourly" as const, price: 20 };
    const result = addAvailabilityWindow([window, daily], next);
    expect(result).toHaveLength(4);
    expect(result.filter((item) => item.package_type === "hourly")).toHaveLength(3);
    expect(result.filter((item) => item.package_type === "daily")).toHaveLength(1);
  });

  it("builds weekly windows for selected Jerusalem weekdays within a 60-day horizon", () => {
    const result = generateWeeklyWindows("2030-01-01", [2], "08:00", "10:00", "hourly", 15, 14);
    expect(result).toHaveLength(2);
    expect(result.every((item) => item.package_type === "hourly" && item.price === 15)).toBe(true);
    expect(new Date(result[0].start_at).toISOString()).toBe("2030-01-01T06:00:00.000Z");
  });
});
