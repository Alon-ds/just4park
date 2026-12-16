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

  it("marks other commands as unsupported", () => {
    expect(parseVoiceCommand(BOOKINGS)).toMatchObject({ intent: "unsupported", status: "unsupported", matches: [] });
    expect(parseVoiceCommand(CANCEL_AT_PLACE)).toMatchObject({ intent: "unsupported", status: "unsupported" });
    expect(parseVoiceCommand("what is the weather")).toMatchObject({ intent: "unsupported" });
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
