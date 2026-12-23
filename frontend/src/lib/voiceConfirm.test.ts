import { describe, expect, it } from "vitest";
import { parseSpokenAnswer } from "./voiceConfirm";

describe("parseSpokenAnswer", () => {
  it.each([["כן", "yes"], ["בטח", "yes"], ["לא", "no"], ["הבא", "next"], ["חזור", "repeat"], ["yes", "yes"]])(
    "%s -> %s", (t, a) => expect(parseSpokenAnswer(t)).toBe(a),
  );
  it("ignores long or unrelated speech", () => {
    expect(parseSpokenAnswer("תמצא לי חניה ליד שרונה")).toBeNull();
    expect(parseSpokenAnswer("")).toBeNull();
  });
  it("never treats booking/payment words as an answer", () => {
    expect(parseSpokenAnswer("שלם")).toBeNull();
    expect(parseSpokenAnswer("הזמן")).toBeNull();
  });
});
