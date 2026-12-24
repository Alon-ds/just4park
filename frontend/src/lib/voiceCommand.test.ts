import { describe, expect, it } from "vitest";
import { PLACES } from "./places";
import { normalizeTranscript, parseVoiceCommand, relatedPlaces, resolveTypedDestination, typedDestinationText } from "./voiceCommand";

const sarona = PLACES.find((p) => p.id === "sarona")!;

function expectPlace(text: string, id: string, language: "he" | "en") {
  const r = parseVoiceCommand(text);
  expect(r.ok, text).toBe(true);
  if (!r.ok) return;
  const place = PLACES.find((p) => p.id === id)!;
  expect(r.place_id).toBe(id);
  expect(r.latitude).toBe(place.lat);
  expect(r.longitude).toBe(place.lon);
  expect(r.intent).toBe("search_parking");
  expect(r.language).toBe(language);
  expect(r.transcript).toBe(text);
}

describe("parseVoiceCommand", () => {
  it("parses Hebrew commands", () => {
    expectPlace("תמצא לי חניה ליד שרונה", "sarona", "he");
    expectPlace("חניה ליד שרונה", "sarona", "he");
    expectPlace("תמצא חניון ליד כיכר רבין", "rabin", "he");
  });

  it("tolerates Hebrew plene/defective spelling that the transcriber may choose", () => {
    // Amazon Transcribe wrote "דיזינגוף" (extra yod); the curated name is "דיזנגוף".
    expectPlace("חניה ליד כיכר דיזינגוף", "dizengoff", "he");
    expectPlace("חניה ליד דיזנגוף", "dizengoff", "he");
    expectPlace("תמצא חניה ליד כיכר רבין", "rabin", "he");
    expectPlace("חניה ליד איכילוב", "ichilov", "he");
  });

  it("does not match unrelated places through the spelling tolerance", () => {
    const r = parseVoiceCommand("חניה ליד כיכר ציון");
    expect(r.ok).toBe(false);
  });

  it("parses English commands", () => {
    expectPlace("Find parking near Sarona", "sarona", "en");
    expectPlace("Parking near Dizengoff Square", "dizengoff", "en");
  });

  it("returns exact coordinates for the example", () => {
    const r = parseVoiceCommand("תמצא לי חניה ליד שרונה");
    expect(r).toMatchObject({ ok: true, latitude: sarona.lat, longitude: sarona.lon, confidence: "high" });
  });

  it("matches aliases, including English aliases in a Hebrew sentence", () => {
    expectPlace("חניה ליד Azrieli", "azrieli", "he");
    expectPlace("parking near Kikar Hamedina", "medinat-hakikar", "en");
  });

  it("matches a partial name with medium confidence", () => {
    const r = parseVoiceCommand("חניה ליד דיזנגוף");
    expect(r).toMatchObject({ ok: true, place_id: "dizengoff", confidence: "medium" });
  });

  it("handles an attached Hebrew preposition", () => {
    expectPlace("חניה בשרונה", "sarona", "he");
  });

  it("ignores punctuation, extra spaces and case", () => {
    expectPlace("  תמצא   לי חניה,  ליד  שרונה!!  ", "sarona", "he");
    expectPlace("FIND   PARKING, near   SARONA.", "sarona", "en");
  });

  it("rejects an empty transcript", () => {
    expect(parseVoiceCommand("   ")).toMatchObject({ ok: false, reason: "empty_transcript" });
    expect(parseVoiceCommand("...")).toMatchObject({ ok: false, reason: "empty_transcript" });
  });

  it("rejects an unknown destination without coordinates", () => {
    const r = parseVoiceCommand("תמצא לי חניה ליד הר הצופים");
    expect(r).toMatchObject({ ok: false, reason: "unknown_destination", destination_text: "הר הצופים" });
    expect(r).not.toHaveProperty("latitude");
  });

  it("rejects a command without a destination", () => {
    expect(parseVoiceCommand("תמצא לי חניה")).toMatchObject({ ok: false, reason: "unknown_destination" });
  });

  it("reports ambiguous destinations with candidates", () => {
    const r = parseVoiceCommand("חניה ליד תל אביב");
    expect(r.ok).toBe(false);
    if (r.ok) return;
    expect(r.reason).toBe("ambiguous_destination");
    expect(r.candidates!.length).toBeGreaterThan(1);
  });

  it("takes a whole driving sentence to a known place without a parking word", () => {
    expectPlace("אני נוסע לכיכר דיזנגוף", "dizengoff", "he");
    expectPlace("אני בדרך לשרונה", "sarona", "he");
    expectPlace("תקח אותי לעזריאלי", "azrieli", "he");
  });

  it.each(["שרונה", "אני נוסע לעזריאלי חולון", "אני נוסע לרחוב גורדון", "אני נוסע משרונה", "אני נוסע לשם", "נוסעים להזמין בשרונה"])(
    "does not take %s without a parking word", (text) => {
      expect(parseVoiceCommand(text)).toMatchObject({ ok: false, reason: "unsupported_intent" });
    });

  it("rejects unsupported intents", () => {
    expect(parseVoiceCommand("מה מזג האוויר בשרונה")).toMatchObject({ ok: false, reason: "unsupported_intent" });
    expect(parseVoiceCommand("What time is it")).toMatchObject({ ok: false, reason: "unsupported_intent" });
  });

  it("never treats booking, payment or cancellation as a search", () => {
    for (const text of ["הזמן חניה ליד שרונה", "בטל חניה ליד שרונה", "שלם על חניה ליד שרונה", "book parking near Sarona"]) {
      expect(parseVoiceCommand(text), text).toMatchObject({ ok: false, reason: "unsupported_intent" });
    }
  });

  it("handles mixed Hebrew and English", () => {
    expectPlace("תמצא parking ליד Sarona", "sarona", "he");
  });

  it("preserves the original transcript on failure", () => {
    const text = "  משהו לא ברור ";
    expect(parseVoiceCommand(text).transcript).toBe(text);
  });
});

describe("normalizeTranscript", () => {
  it("strips niqqud and punctuation", () => {
    expect(normalizeTranscript("שָׁרוֹנָה!")).toBe("שרונה");
  });
});

describe("resolveTypedDestination", () => {
  it.each([
    ["חניה ליד כיכר דיזנגוף", "dizengoff", "high"],
    ["תמצא לי חניה בכיכר דיזנגוף", "dizengoff", "high"],
    ["parking near Dizengoff Square", "dizengoff", "high"],
    ["כיכר דיזנגוף", "dizengoff", "high"],
    ["כיכר דיזינגוף", "dizengoff", "high"],
    ["Dizengoff Square", "dizengoff", "high"],
    ["דיזנגוף", "dizengoff", "medium"],
    ["הברזל 20", "barzel-20", undefined],
  ] as const)("resolves %s", (text, id, confidence) => {
    const r = resolveTypedDestination(text);
    expect(r?.place.id).toBe(id);
    if (confidence) expect(r?.confidence).toBe(confidence);
  });

  it.each([
    ["an unknown place", "הר הצופים"],
    ["an ambiguous name", "תל אביב"],
    ["an ambiguous category", "כיכר"],
    ["a category that only one curated place happens to use", "פארק"],
    ["a category that only one curated place happens to use", "חוף"],
    ["a street address that is not the curated place", "גורדון 20"],
    ["a parking phrase without a place", "חניה ליד"],
    ["empty text", "   "],
  ])("returns null for %s", (_why, text) => {
    expect(resolveTypedDestination(text)).toBeNull();
  });

  it.each([
    "עזריאלי חולון", "קניון עזריאלי חיפה", "שרונה נתניה", "גורדון גבעתיים", "רחוב גורדון", "ברחוב גורדון",
    "התחנה המרכזית", "חניה ליד עזריאלי חולון", "רמת גן ליד עזריאלי", "שדרות רוטשילד", "בשדרות רוטשילד",
    "רחוב דיזנגוף", "כיכר דיזנגוף סנטר", "Azrieli Holon", "Gordon street",
  ])("does not replace %s with a curated place that is only part of it", (text) => {
    expect(resolveTypedDestination(text)).toBeNull();
  });

  it.each([
    ["Menachem Begin Park", "menachem-begin-park"],
    ["שדרות רוטשילד 1", "rothschild-1"],
    ["חניה בבקשה ליד שרונה", "sarona"],
    ["לשרונה", "sarona"],
  ])("still takes the full name %s", (text, id) => {
    expect(resolveTypedDestination(text)).toMatchObject({ place: { id }, confidence: "high" });
  });

  it("never resolves booking, payment, cancellation or appeal requests", () => {
    for (const verb of ["הזמן", "בטל", "שלם על", "ערער על"]) {
      expect(resolveTypedDestination(`${verb} חניה ליד שרונה`), verb).toBeNull();
    }
  });
});

describe("typedDestinationText", () => {
  it("drops a leading parking phrase and leaves a plain address untouched", () => {
    expect(typedDestinationText("חניה ליד רחוב בוגרשוב")).toBe("רחוב בוגרשוב");
    expect(typedDestinationText(" בוגרשוב 12, תל אביב ")).toBe("בוגרשוב 12, תל אביב");
  });

  it("returns nothing for a blocked request", () => {
    expect(typedDestinationText("בטל חניה ליד שרונה")).toBe("");
  });
});

describe("relatedPlaces", () => {
  it("offers the curated place for a click when extra words prevent applying it", () => {
    expect(relatedPlaces("כיכר דיזנגוף תל אביב").map((p) => p.id)).toEqual(["dizengoff"]);
    expect(relatedPlaces("קניון עזריאלי").map((p) => p.id)).toEqual(["azrieli"]);
    expect(relatedPlaces("הר הצופים")).toEqual([]);
    expect(relatedPlaces("בטל חניה ליד שרונה")).toEqual([]);
  });
});

describe("the square, as transcribers write it after ל and ב", () => {
  // "לכיכר" is pronounced "le-khikar", which speech to text returns as "לחיכר".
  it.each(["חיכר דיזנגוף", "לחיכר דיזנגוף", "חניה בחיכר דיזנגוף", "חניה ליד חיכר דיזנגוף"])("understands %s", (text) => {
    expect(resolveTypedDestination(text)).toMatchObject({ place: { name: "כיכר דיזנגוף" }, confidence: "high" });
  });

  it("still does not guess which square a bare word means", () => {
    expect(resolveTypedDestination("חיכר")).toBeNull();
  });
});
