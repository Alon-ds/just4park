import test from "node:test";
import assert from "node:assert/strict";
import { announceResolution } from "./announce.ts";
import { he } from "../i18n/he.ts";
import type { VoiceResolution } from "../api/client.ts";

const r = (o: Partial<VoiceResolution>): VoiceResolution => ({
  status: "resolved", label: "כיכר דיזנגוף", latitude: 32.0779, longitude: 34.774, source: "landmark",
  spoken_as: null, distance_to_landmark_m: null, confidence: "high", candidates: [], ...o,
});

test("resolved high searches immediately", () => {
  assert.deepEqual(announceResolution(r({})), { message: he.voice.searching("כיכר דיזנגוף"), needsConfirmation: false });
});

test("resolved low asks first", () => {
  assert.deepEqual(announceResolution(r({ confidence: "low" })), { message: he.voice.confirmAsk("כיכר דיזנגוף"), needsConfirmation: true });
});

test("snapped high names both places, no confirmation", () => {
  const a = announceResolution(r({ source: "snapped", spoken_as: "רחוב בוגרשוב" }));
  assert.equal(a.message, "רחוב בוגרשוב, מחפש ליד כיכר דיזנגוף");
  assert.equal(a.needsConfirmation, false);
});

test("snapped low asks first", () => {
  const a = announceResolution(r({ source: "snapped", spoken_as: "רחוב בוגרשוב", confidence: "low" }));
  assert.deepEqual(a, { message: he.voice.confirmAsk("כיכר דיזנגוף"), needsConfirmation: true });
});

test("ambiguous asks about the first candidate", () => {
  const a = announceResolution(r({
    status: "ambiguous", label: null, latitude: null, longitude: null,
    candidates: [{ label: "א", latitude: 1, longitude: 2 }, { label: "ב", latitude: 3, longitude: 4 }],
  }));
  assert.deepEqual(a, { message: he.voice.confirmAsk("א"), needsConfirmation: true });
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

test("decideAfterResolve: ambiguous always asks", () => {
  for (const flag of [false, true]) assert.equal(decideAfterResolve(r({ status: "ambiguous" }), flag), "ask");
});

test("decideAfterResolve: resolved high and medium search", () => {
  for (const confidence of ["high", "medium"] as const)
    for (const flag of [false, true]) assert.equal(decideAfterResolve(r({ confidence }), flag), "search");
});

test("decideAfterResolve: resolved low asks unless the resolved place was already confirmed", () => {
  assert.equal(decideAfterResolve(r({ confidence: "low" }), false), "ask");
  assert.equal(decideAfterResolve(r({ confidence: "low" }), true), "search");
});

import { confirmPrompt } from "./announce.ts";
test("confirmPrompt appends the one-line notes after the question", () => {
  assert.equal(confirmPrompt("הבימה", []), he.voice.confirmAsk("הבימה"));
  assert.equal(confirmPrompt("הבימה", [he.voice.ignoredEv]), `${he.voice.confirmAsk("הבימה")}. ${he.voice.ignoredEv}`);
});
