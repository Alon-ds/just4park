import { describe, expect, it } from "vitest";
import { shekelsToAgorot } from "./money";

describe("shekelsToAgorot", () => {
  it.each([
    ["0", 0],
    ["10.5", 1050],
    ["10.50", 1050],
    ["19.99", 1999],
    [".5", 50],
    ["10.509", 1050], // never raises the user's limit
  ])("converts %s shekels to %i agorot", (input, expected) => {
    expect(shekelsToAgorot(input)).toBe(expected);
  });

  it("treats an empty field as no limit", () => {
    expect(shekelsToAgorot("")).toBeNull();
  });
});
