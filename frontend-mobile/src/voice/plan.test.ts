import test from "node:test";
import assert from "node:assert/strict";
import { planFromInterpretation } from "./plan.ts";
import { he } from "../i18n/he.ts";

const base = {
  request_id: "r",
  intent: "search_parking",
  confidence: "high",
  destination_text: null,
  start_at: null,
  duration_minutes: null,
  max_price_per_hour: null,
  filters: [],
  follow_up: null,
  needs_confirmation: false,
  reason: null,
} as const;
const make = (o: object) => ({ ...base, ...o }) as any;

test("blocked_action becomes a message", () => {
  assert.deepEqual(planFromInterpretation(make({ reason: "blocked_action" })), { kind: "message", message: he.voice.blocked });
});

test("refine_search cheaper becomes a price sort", () => {
  assert.deepEqual(planFromInterpretation(make({ intent: "refine_search", follow_up: "cheaper" })), { kind: "sort", by: "price" });
});

test("a spoken destination with follow_up next is a search, not a read", () => {
  const p = planFromInterpretation(make({ destination_text: "הבימה", follow_up: "next" }));
  assert.equal(p.kind, "search");
});

test("unsupported intent gives the unsupported message", () => {
  assert.deepEqual(planFromInterpretation(make({ intent: "unsupported" })), { kind: "message", message: he.voice.unsupported });
});

test("a destination is searched by default, also when the model is unsure", () => {
  for (const extra of [{ confidence: "low" }, { needs_confirmation: true }]) {
    const p = planFromInterpretation(make({ destination_text: "הבימה", ...extra }));
    assert.equal(p.kind === "search" && p.needsConfirmation, false);
  }
});

test("the city that the server put back reaches the resolver, which asks if the place is elsewhere", () => {
  const p = planFromInterpretation(make({ destination_text: "עזריאלי חולון", confidence: "low", needs_confirmation: true }));
  assert.equal(p.kind === "search" && p.search.destinationText, "עזריאלי חולון");
});

test("a blocked action wins over a destination", () => {
  const p = planFromInterpretation(make({ destination_text: "הבימה", reason: "blocked_action" }));
  assert.deepEqual(p, { kind: "message", message: he.voice.blocked });
});

test("a confident destination does not", () => {
  const p = planFromInterpretation(make({ destination_text: "הבימה" }));
  assert.equal(p.kind === "search" && p.needsConfirmation, false);
});

test("accessible, covered and ev filters ask first and name what is ignored", () => {
  const p = planFromInterpretation(make({ destination_text: "הבימה", filters: ["accessible", "covered", "ev"] }));
  assert.equal(p.kind, "search");
  if (p.kind !== "search") return;
  assert.equal(p.needsConfirmation, true);
  assert.deepEqual(p.ignoredNotes, [he.voice.ignoredAccessible, he.voice.ignoredCovered, he.voice.ignoredEv]);
});

test("a private filter alone is honoured, with no question and no note", () => {
  const p = planFromInterpretation(make({ destination_text: "הבימה", filters: ["private"] }));
  assert.equal(p.kind === "search" && p.needsConfirmation, false);
  assert.deepEqual(p.kind === "search" && p.ignoredNotes, []);
});
