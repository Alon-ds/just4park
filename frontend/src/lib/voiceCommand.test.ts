import { describe, expect, it } from "vitest";
import { PLACES } from "./places";
import { parseVoiceCommand } from "./voiceCommand";

// Hebrew test strings are written as Unicode escapes (repo rule: English-only source).
const FIND_SARONA = "\u05ea\u05de\u05e6\u05d0 \u05dc\u05d9 \u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05e9\u05e8\u05d5\u05e0\u05d4"; // find_sarona
const PREFIXED = "\u05d7\u05e0\u05d9\u05d4 \u05d1\u05e9\u05e8\u05d5\u05e0\u05d4"; // prefixed
const WANT_DIZ = "\u05d0\u05e0\u05d9 \u05e8\u05d5\u05e6\u05d4 \u05dc\u05d7\u05e0\u05d5\u05ea \u05d1\u05db\u05d9\u05db\u05e8 \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3"; // want_diz
const PLACE_ONLY = "\u05e9\u05e8\u05d5\u05e0\u05d4"; // place_only
const PUNCT = "\u05ea\u05de\u05e6\u05d0 \u05dc\u05d9 \u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3, \u05e9\u05e8\u05d5\u05e0\u05d4!"; // punct
const AMBIG_TLV = "\u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1"; // ambig_tlv
const AMBIG_MARKET = "\u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05e9\u05d5\u05e7"; // ambig_market
const AMBIG_PORT = "\u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05d4\u05e0\u05de\u05dc"; // ambig_port
const UNKNOWN_HOME = "\u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05d4\u05d1\u05d9\u05ea \u05e9\u05dc\u05d9"; // unknown_home
const UNKNOWN_KOTEL = "\u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05d4\u05db\u05d5\u05ea\u05dc"; // unknown_kotel
const NO_DEST = "\u05ea\u05de\u05e6\u05d0 \u05dc\u05d9 \u05d7\u05e0\u05d9\u05d4"; // no_dest
const BOOKINGS = "\u05ea\u05e8\u05d0\u05d4 \u05dc\u05d9 \u05d0\u05ea \u05d4\u05d4\u05d6\u05de\u05e0\u05d5\u05ea \u05e9\u05dc\u05d9"; // bookings
const CANCEL_AT_PLACE = "\u05d1\u05d8\u05dc \u05d4\u05d6\u05de\u05e0\u05d4 \u05d1\u05e9\u05e8\u05d5\u05e0\u05d4"; // cancel_at_place
const BLUMFIELD = "\u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05d0\u05e6\u05d8\u05d3\u05d9\u05d5\u05df \u05d1\u05dc\u05d5\u05de\u05e4\u05d9\u05dc\u05d3"; // blumfield
const NIQQUD = "\u05ea\u05b4\u05de\u05b0\u05e6\u05b8\u05d0 \u05dc\u05b4\u05d9 \u05d7\u05b2\u05e0\u05b8\u05d9\u05b8\u05d4 \u05dc\u05b0\u05d9\u05b7\u05d3 \u05e9\u05b8\u05c1\u05e8\u05d5\u05b9\u05e0\u05b8\u05d4"; // niqqud
const CHEAPER = "\u05ea\u05de\u05e6\u05d0 \u05d7\u05e0\u05d9\u05d4 \u05d9\u05d5\u05ea\u05e8 \u05d6\u05d5\u05dc\u05d4";
const LESS_EXPENSIVE = "\u05d7\u05e0\u05d9\u05d4 \u05e4\u05d7\u05d5\u05ea \u05d9\u05e7\u05e8\u05d4";
const CLOSER = "\u05ea\u05de\u05e6\u05d0 \u05de\u05e9\u05d4\u05d5 \u05d9\u05d5\u05ea\u05e8 \u05e7\u05e8\u05d5\u05d1";
const CLOSER_2 = "\u05d7\u05e0\u05d9\u05d4 \u05e7\u05e8\u05d5\u05d1 \u05d9\u05d5\u05ea\u05e8";
const FIRST_LOT = "\u05d1\u05d7\u05e8 \u05d0\u05ea \u05d4\u05d7\u05e0\u05d9\u05d5\u05df \u05d4\u05e8\u05d0\u05e9\u05d5\u05df";
const PRICE_Q = "\u05de\u05d4 \u05d4\u05de\u05d7\u05d9\u05e8";
const HOW_MUCH = "\u05db\u05de\u05d4 \u05d6\u05d4 \u05e2\u05d5\u05dc\u05d4";
const NAVIGATE = "\u05e0\u05d5\u05d5\u05d8 \u05d0\u05dc\u05d9\u05d5";
const TAKE_ME = "\u05e7\u05d7 \u05d0\u05d5\u05ea\u05d9 \u05dc\u05e9\u05dd";
const PAY = "\u05ea\u05e9\u05dc\u05dd \u05e2\u05dc \u05d4\u05d7\u05e0\u05d9\u05d4";
const CHEAP_AT_PLACE = "\u05ea\u05de\u05e6\u05d0 \u05d7\u05e0\u05d9\u05d4 \u05d6\u05d5\u05dc\u05d4 \u05dc\u05d9\u05d3 \u05e9\u05e8\u05d5\u05e0\u05d4";
const NEAR_PLACE = "\u05d7\u05e0\u05d9\u05d4 \u05e7\u05e8\u05d5\u05d1 \u05dc\u05e9\u05e8\u05d5\u05e0\u05d4";

const ids = (c: ReturnType<typeof parseVoiceCommand>) => c.matches.map((m) => m.id).sort();

describe("parseVoiceCommand", () => {
  it("matches a Hebrew parking request to the curated place", () => {
    const sarona = PLACES.find((p) => p.id === "sarona")!;
    const result = parseVoiceCommand(FIND_SARONA);
    expect(result).toMatchObject({ intent: "search_parking", language: "he", status: "matched", destination: sarona.name });
    expect(result.matches).toEqual([{ id: "sarona", name: sarona.name, lat: sarona.lat, lon: sarona.lon, score: 1 }]);
  });

  it("matches a place with an attached Hebrew prefix", () => {
    expect(ids(parseVoiceCommand(PREFIXED))).toEqual(["sarona"]);
  });

  it("matches a multi-word place from a longer sentence", () => {
    const result = parseVoiceCommand(WANT_DIZ);
    expect(result.status).toBe("matched");
    expect(ids(result)).toEqual(["dizengoff"]);
  });

  it("matches an English request and reports the language", () => {
    const result = parseVoiceCommand("Find me parking near Sarona please");
    expect(result).toMatchObject({ intent: "search_parking", language: "en", status: "matched" });
    expect(ids(result)).toEqual(["sarona"]);
  });

  it("treats a bare place name as a parking search", () => {
    expect(parseVoiceCommand(PLACE_ONLY)).toMatchObject({ intent: "search_parking", status: "matched" });
  });

  it("ignores punctuation and Hebrew vowel marks", () => {
    expect(ids(parseVoiceCommand(PUNCT))).toEqual(["sarona"]);
    expect(ids(parseVoiceCommand(NIQQUD))).toEqual(["sarona"]);
  });

  it("asks for clarification when several places fit", () => {
    const tlv = parseVoiceCommand(AMBIG_TLV);
    expect(tlv.status).toBe("ambiguous");
    expect(ids(tlv)).toEqual(["expo-tel-aviv", "tel-aviv-port", "tel-aviv-university"]);
    expect(tlv.destination).toBeNull();
    expect(ids(parseVoiceCommand(AMBIG_MARKET))).toEqual(["carmel", "levinsky-market"]);
    expect(ids(parseVoiceCommand(AMBIG_PORT))).toEqual(["jaffa", "tel-aviv-port"]);
  });

  it("never guesses an unknown destination", () => {
    const home = parseVoiceCommand(UNKNOWN_HOME);
    expect(home).toMatchObject({ intent: "search_parking", status: "not_found", matches: [] });
    expect(home.destination).not.toBeNull();
    expect(parseVoiceCommand(UNKNOWN_KOTEL)).toMatchObject({ status: "not_found", matches: [] });
  });

  it("reports a missing destination", () => {
    expect(parseVoiceCommand(NO_DEST)).toMatchObject({ intent: "search_parking", status: "not_found", destination: null });
  });

  it("marks commands it does not understand as unsupported", () => {
    expect(parseVoiceCommand("what is the weather")).toMatchObject({ intent: "unsupported", status: "unsupported", reason: "unknown", matches: [] });
    expect(parseVoiceCommand("   ")).toMatchObject({ intent: "unsupported", language: "unknown" });
  });

  it("matches aliases", () => {
    expect(ids(parseVoiceCommand(BLUMFIELD))).toEqual(["blumfield"]);
    expect(ids(parseVoiceCommand("parking at Azrieli"))).toEqual(["azrieli"]);
  });

  it("only uses the places it is given", () => {
    const only = PLACES.filter((p) => p.id === "carmel");
    expect(parseVoiceCommand(FIND_SARONA, only).status).toBe("not_found");
    expect(ids(parseVoiceCommand(AMBIG_MARKET, only))).toEqual(["carmel"]);
  });
});

describe("parseVoiceCommand follow-up commands", () => {
  const intent = (text: string) => parseVoiceCommand(text);

  it.each([
    [CHEAPER, "sort_price"],
    [LESS_EXPENSIVE, "sort_price"],
    ["find cheaper parking", "sort_price"],
    [CLOSER, "sort_distance"],
    [CLOSER_2, "sort_distance"],
    ["find something closer", "sort_distance"],
    [FIRST_LOT, "select_first"],
    ["select the first parking lot", "select_first"],
    [PRICE_Q, "read_price"],
    [HOW_MUCH, "read_price"],
    ["what is the price", "read_price"],
    ["how much is it", "read_price"],
    [NAVIGATE, "navigate"],
    [TAKE_ME, "navigate"],
    ["navigate there", "navigate"],
    [BOOKINGS, "show_bookings"],
    ["show my bookings", "show_bookings"],
  ])("understands %s as %s", (text, expected) => {
    expect(intent(text)).toMatchObject({ intent: expected, status: "command", matches: [], reason: null });
  });

  it("never runs bookings, payments or cancellations by voice", () => {
    for (const text of [PAY, CANCEL_AT_PLACE, "book parking at Sarona", "pay for parking", "cancel my booking"]) {
      expect(intent(text)).toMatchObject({ intent: "unsupported", status: "unsupported", reason: "transaction" });
    }
  });

  it("treats a named place as a new search, not a follow-up", () => {
    expect(intent(CHEAP_AT_PLACE)).toMatchObject({ intent: "search_parking", status: "matched" });
    expect(ids(intent(CHEAP_AT_PLACE))).toEqual(["sarona"]);
    expect(intent(NEAR_PLACE)).toMatchObject({ intent: "search_parking", status: "matched" });
  });

  it("does not take a plain parking search for a follow-up", () => {
    expect(intent(FIND_SARONA).intent).toBe("search_parking");
    expect(intent(NO_DEST)).toMatchObject({ intent: "search_parking", status: "not_found" });
  });
});
