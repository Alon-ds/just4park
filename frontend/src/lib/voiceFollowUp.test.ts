import { describe, expect, it } from "vitest";
import { parseFollowUp } from "./voiceFollowUp";

describe("parseFollowUp", () => {
  it.each([
    ["בחר את הראשון", "select_first"],
    ["מה המחיר שלו?", "ask_price"],
    ["תמצא לי משהו זול יותר", "sort_cheaper"],
    ["תמצא משהו קרוב יותר", "sort_closer"],
    ["נווט אותי לשם", "navigate"],
    ["תראה לי חניונים פרטיים", "show_private"],
    ["הצג את ההזמנות שלי", "open_bookings"],
    ["Select the first one", "select_first"],
    ["how much is it", "ask_price"],
    ["show me cheaper options", "sort_cheaper"],
  ])("%s -> %s", (text, intent) => {
    expect(parseFollowUp(text)).toBe(intent);
  });

  it("returns null for empty or unrelated speech", () => {
    expect(parseFollowUp("")).toBeNull();
    expect(parseFollowUp("מה מזג האוויר")).toBeNull();
  });

  it("never maps booking, payment, cancellation or appeals to a follow-up", () => {
    for (const text of ["הזמן את הראשון", "בטל את ההזמנות שלי", "שלם על החניון הפרטי", "book the first one", "cancel my bookings", "ערער על הדוח"]) {
      expect(parseFollowUp(text), text).toBeNull();
    }
  });
});
