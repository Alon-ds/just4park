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

test("low confidence needs confirmation", () => {
  const p = planFromInterpretation(make({ destination_text: "הבימה", confidence: "low" }));
  assert.equal(p.kind === "search" && p.needsConfirmation, true);
});

test("needs_confirmation needs confirmation", () => {
  const p = planFromInterpretation(make({ destination_text: "הבימה", needs_confirmation: true }));
  assert.equal(p.kind === "search" && p.needsConfirmation, true);
});

test("a confident destination does not", () => {
  const p = planFromInterpretation(make({ destination_text: "הבימה" }));
  assert.equal(p.kind === "search" && p.needsConfirmation, false);
});
