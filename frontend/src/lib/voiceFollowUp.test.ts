import { describe, expect, it } from "vitest";
import { parseFollowUp, placeSignal, sortPreference } from "./voiceFollowUp";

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

describe("sortPreference", () => {
  it.each([
    ["אני נוסע לכיכר דיזנגוף תמצא לי את החניה הכי זולה", "price"],
    ["חניה זולה ליד שרונה", "price"],
    ["the cheapest parking near Sarona", "price"],
    ["חניה הכי קרובה לשרונה", "distance"],
    ["החניה הקרובה ביותר לשרונה", "distance"],
    ["closest parking to Sarona", "distance"],
    ["חניה קרובה לשרונה", null],
    ["חניה ליד שרונה", null],
  ])("%s -> %s", (text, sort) => {
    expect(sortPreference(text)).toBe(sort);
  });
});

describe("placeSignal", () => {
  it.each([
    "בחר את הראשון", "מה המחיר שלו?", "תמצא לי משהו זול יותר", "תמצא משהו קרוב יותר", "נווט אותי לשם", "תראה לי חניונים פרטיים",
    "הצג את ההזמנות שלי", "Select the first one", "how much is it", "show me cheaper options", "כמה עולה החניה הזאת",
    "תמצא לי את החניה הכי זולה", "take me there", "תמצא לי חניה פרטית", "אני נוסע לשם",
    "נווט עכשיו", "כמה עולה לשעה", "כמה עולה לשעתיים", "כמה עולה לשלוש שעות", "כמה עולה לארבע שעות", "navigate now", "how much per hour",
  ])("a follow-up without a place: %s", (text) => {
    expect(placeSignal(text)).toBe("none");
  });

  it.each([
    "אני נוסע לכיכר דיזנגוף תמצא לי חניה פרטית", "אני נוסע לכיכר דיזנגוף תמצא לי את החניה הכי זולה",
    "אני נוסע לבוגרשוב כמה עולה שם חניה", "take me to Dizengoff Square", "קח אותי להרצל 5 חניה פרטית",
    "כמה עולה חניה ליד בוגרשוב", "חניה פרטית בשרונה", "כמה עולה לשעה ליד בוגרשוב", "נווט עכשיו לכיכר דיזנגוף", "אני הולך לבוגרשוב כמה עולה לשעה",
  ])("a place is named: %s", (text) => {
    expect(placeSignal(text)).toBe("named");
  });

  it.each(["תראה לי חניה פרטית בחולון", "מה המחיר מחר"])("a word that may be a place: %s", (text) => {
    expect(placeSignal(text)).toBe("maybe");
  });
});
