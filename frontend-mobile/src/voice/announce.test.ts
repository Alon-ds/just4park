import test from "node:test";
import assert from "node:assert/strict";
import { announceResolution, isWorthSaying } from "./announce.ts";
import { he } from "../i18n/he.ts";
import type { VoiceResolution } from "../api/client.ts";

const r = (o: Partial<VoiceResolution>): VoiceResolution => ({
  status: "resolved", label: "כיכר דיזנגוף", latitude: 32.0779, longitude: 34.774, source: "landmark",
  spoken_as: null, distance_to_landmark_m: null, confidence: "high", confirm_recommended: false, candidates: [], ...o,
});

test("resolved high searches immediately", () => {
  assert.deepEqual(announceResolution(r({})), { message: he.voice.searching("כיכר דיזנגוף"), needsConfirmation: false });
});

test("resolved low is searched by default", () => {
  assert.deepEqual(announceResolution(r({ confidence: "low" })), { message: he.voice.searching("כיכר דיזנגוף"), needsConfirmation: false });
});

test("a place in another city than the named one asks first, whatever the confidence", () => {
  for (const confidence of ["high", "medium", "low"] as const)
    assert.deepEqual(
      announceResolution(r({ confidence, source: "geocoded", confirm_recommended: true, label: "הרצל 5, חולון" })),
      { message: he.voice.confirmAsk("הרצל 5, חולון"), needsConfirmation: true },
    );
});

test("snapped high names both places, no confirmation", () => {
  const a = announceResolution(r({ source: "snapped", spoken_as: "רחוב בוגרשוב" }));
  assert.equal(a.message, "רחוב בוגרשוב, מחפש ליד כיכר דיזנגוף");
  assert.equal(a.needsConfirmation, false);
});

test("snapped low is searched and names both places", () => {
  const a = announceResolution(r({ source: "snapped", spoken_as: "בוגרשוב", confidence: "low" }));
  assert.deepEqual(a, { message: "בוגרשוב, מחפש ליד כיכר דיזנגוף", needsConfirmation: false });
});

test("only a choice the driver may not expect is said aloud", () => {
  assert.equal(isWorthSaying(r({})), false);
  assert.equal(isWorthSaying(r({ source: "geocoded" })), false);
  assert.equal(isWorthSaying(r({ source: "snapped" })), true);
  assert.equal(isWorthSaying(r({ source: "geocoded", confidence: "low" })), true);
});

test("ambiguous from an older server uses the first candidate", () => {
  const a = announceResolution(r({
    status: "ambiguous", label: null, latitude: null, longitude: null,
    candidates: [{ label: "א", latitude: 1, longitude: 2 }, { label: "ב", latitude: 3, longitude: 4 }],
  }));
  assert.deepEqual(a, { message: he.voice.searching("א"), needsConfirmation: false });
});

test("out_of_area", () => {
  assert.deepEqual(announceResolution(r({ status: "out_of_area" })), { message: he.voice.outOfArea, needsConfirmation: false });
});

test("not_found", () => {
  assert.deepEqual(announceResolution(r({ status: "not_found" })), { message: he.voice.notFound, needsConfirmation: false });
});

import { decideAfterResolve } from "./announce.ts";

test("decideAfterResolve: out_of_area and not_found stop", () => {
  for (const status of ["out_of_area", "not_found"] as const)
    for (const flag of [false, true]) assert.equal(decideAfterResolve(r({ status }), flag), "stop");
});

test("decideAfterResolve: every destination that was found is searched, whatever the confidence", () => {
  for (const status of ["resolved", "ambiguous"] as const)
    for (const confidence of ["high", "medium", "low"] as const)
      for (const flag of [false, true]) assert.equal(decideAfterResolve(r({ status, confidence }), flag), "search");
});

test("decideAfterResolve: confirm_recommended asks unless the resolved place was already confirmed", () => {
  assert.equal(decideAfterResolve(r({ confirm_recommended: true }), false), "ask");
  assert.equal(decideAfterResolve(r({ confirm_recommended: true }), true), "search");
});

test("decideAfterResolve: a server without the field is searched", () => {
  const { confirm_recommended: _, ...old } = r({ confidence: "low" });
  assert.equal(decideAfterResolve(old as VoiceResolution, false), "search");
});

import { confirmPrompt } from "./announce.ts";
test("confirmPrompt appends the one-line notes after the question", () => {
  assert.equal(confirmPrompt("הבימה", []), he.voice.confirmAsk("הבימה"));
  assert.equal(confirmPrompt("הבימה", [he.voice.ignoredEv]), `${he.voice.confirmAsk("הבימה")}. ${he.voice.ignoredEv}`);
});
