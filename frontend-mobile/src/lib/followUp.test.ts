import { describe, expect, it } from "vitest";
import type { Lot } from "@/api/types";
import { he } from "@/i18n/he";
import { parseVoiceCommand } from "@/lib/voice/voiceCommand";
import { planFollowUp } from "./followUp";
import { hasHebrewVoice } from "./hebrewVoice";

const lot = (id: string, over: Partial<Lot> = {}): Lot => ({
  id, name: `Lot ${id}`, lat: 32.07, lng: 34.78, status: "AVAILABLE", price: null, ...over,
});
const lots = [
  lot("a", { price: { total: 40, currency: "ILS", isEstimated: false } }),
  lot("b", { price: { total: 15.5, currency: "ILS", isEstimated: true } }),
  lot("c"),
];
const plan = (text: string, list: Lot[] = lots, selected: string | null = null) =>
  planFollowUp(parseVoiceCommand(text), list, selected);

describe("planFollowUp", () => {
  it("sorts by price and by walking distance", () => {
    expect(plan("find cheaper parking")).toMatchObject({ sort: "price", message: he.voice.followUp.sortedByPrice });
    expect(plan("find something closer")).toMatchObject({ sort: "distance", message: he.voice.followUp.sortedByDistance });
  });

  it("selects the first lot of the list as shown", () => {
    expect(plan("select the first parking lot")).toEqual({
      message: he.voice.followUp.selectedFirst("Lot a"),
      selectLotId: "a",
    });
  });

  it("reads the selected lot's price, marking estimates and never inventing one", () => {
    expect(plan("what is the price", lots, "a").message).toBe(he.voice.followUp.price("Lot a", "40 ₪"));
    expect(plan("what is the price", lots, "b").message).toBe(he.voice.followUp.price("Lot b", "\u05db\u05be15.50 ₪"));
    expect(plan("what is the price", lots, "c").message).toBe(he.voice.followUp.priceUnknown("Lot c"));
  });

  it("asks for a selection before reading a price or navigating", () => {
    expect(plan("what is the price").message).toBe(he.voice.followUp.noSelection);
    expect(plan("navigate there").message).toBe(he.voice.followUp.noSelection);
    expect(plan("navigate there", lots, "gone").message).toBe(he.voice.followUp.noSelection); // not in the list any more
  });

  it("offers navigation as a tap for the selected lot", () => {
    const result = plan("navigate there", [lot("a", { lat: 1.5, lng: 2.5 })], "a");
    expect(result.action).toEqual({ kind: "navigate", label: he.voice.followUp.navigateAction, lat: 1.5, lng: 2.5 });
  });

  it("says to search first when there are no results, except for bookings", () => {
    for (const text of ["find cheaper parking", "find something closer", "select the first parking lot", "what is the price", "navigate there"]) {
      expect(plan(text, [])).toEqual({ message: he.voice.followUp.noResults });
    }
    expect(plan("show my bookings", []).action).toEqual({ kind: "bookings", label: he.voice.followUp.bookingsAction });
  });

  it("does not turn anything else into an action", () => {
    expect(plan("find parking near Sarona").message).toBe(he.voice.commandUnsupported);
    expect(plan("find cheaper parking").action).toBeUndefined();
  });
});

describe("planFollowUp with Hebrew phrases", () => {
  it.each([
    ["תמצא חניה יותר זולה", { sort: "price" }],
    ["חניה פחות יקרה", { sort: "price" }],
    ["תמצא משהו יותר קרוב", { sort: "distance" }],
    ["בחר את החניון הראשון", { selectLotId: "a" }],
  ])("%s", (text, expected) => {
    expect(plan(text)).toMatchObject(expected);
  });

  it("reads the price of the selected lot and offers navigation as a tap", () => {
    expect(plan("מה המחיר", lots, "a").message).toBe(he.voice.followUp.price("Lot a", "40 ₪"));
    expect(plan("כמה זה עולה", lots, "a").message).toBe(he.voice.followUp.price("Lot a", "40 ₪"));
    expect(plan("נווט אליו", lots, "a").action).toMatchObject({ kind: "navigate" });
    expect(plan("קח אותי לשם", lots, "a").action).toMatchObject({ kind: "navigate" });
  });

  it("offers the bookings screen as a tap", () => {
    expect(plan("תראה לי את ההזמנות שלי").action).toEqual({ kind: "bookings", label: he.voice.followUp.bookingsAction });
  });

  it("is never reached by payment or booking commands, which the parser refuses", () => {
    for (const text of ["תשלם על החניה", "בטל הזמנה בשרונה", "הזמן חניה ליד שרונה"]) {
      const command = parseVoiceCommand(text);
      expect(command.status).toBe("unsupported");
      expect(command.reason).toBe("transaction");
    }
  });
});

describe("hasHebrewVoice", () => {
  it("accepts Hebrew locale codes, old and new", () => {
    expect(hasHebrewVoice([{ language: "en-US" }, { language: "he-IL" }])).toBe(true);
    expect(hasHebrewVoice([{ language: "iw_IL" }])).toBe(true);
    expect(hasHebrewVoice([{ language: "he" }])).toBe(true);
  });
  it("rejects other languages and missing data", () => {
    expect(hasHebrewVoice([{ language: "en-US" }, { language: "hebrew-like" }, {}])).toBe(false);
    expect(hasHebrewVoice([])).toBe(false);
  });
});
