import { describe, expect, it } from "vitest";
import { PLACES } from "./places";
import { normalizeTranscript, parseVoiceCommand } from "./voiceCommand";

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
