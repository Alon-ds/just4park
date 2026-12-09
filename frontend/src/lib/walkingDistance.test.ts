import { describe, expect, it } from "vitest";
import { walkingDistanceCategory } from "./walkingDistance";

describe("walkingDistanceCategory", () => {
  it.each([
    [0, "veryClose"],
    [250, "veryClose"],
    [251, "short"],
    [500, "short"],
    [501, "medium"],
    [800, "medium"],
    [801, "long"],
    [1200, "long"],
    [1201, "far"],
    [null, "unavailable"],
    [undefined, "unavailable"],
    [-1, "unavailable"],
    [Number.NaN, "unavailable"],
  ] as const)("categorizes %s meters", (meters, expected) => {
    expect(walkingDistanceCategory(meters)).toBe(expected);
  });
});
