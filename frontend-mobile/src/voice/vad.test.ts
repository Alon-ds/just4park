import test from "node:test";
import assert from "node:assert/strict";
import { createEndpointDetector, type VadResult } from "./vad.ts";

/** Feeds levels sampled every 100 ms; returns the verdict and the time it was reached. */
function run(level: (ms: number) => number, opts = {}, untilMs = 20000): { verdict: VadResult; at: number } {
  const d = createEndpointDetector(opts);
  for (let t = 0; t <= untilMs; t += 100) {
    const v = d.push(level(t), t);
    if (v !== "continue") return { verdict: v, at: t };
  }
  return { verdict: "continue", at: untilMs };
}

test("speech followed by 1.2 s of silence ends the recording", () => {
  const r = run((t) => (t >= 1000 && t < 3000 ? -20 : -60));
  assert.equal(r.verdict, "end");
  assert.ok(r.at >= 4100 && r.at <= 4300, `ended at ${r.at}`);
});

test("nothing said gives no_speech", () => {
  assert.equal(run(() => -60).verdict, "no_speech");
});

test("a 0.5 s pause inside speech continues", () => {
  const r = run((t) => (t >= 1000 && t < 2000) || (t >= 2500 && t < 3500) ? -20 : -60, {}, 3900);
  assert.equal(r.verdict, "continue");
});

test("a noisy floor at -30 dB still ends after speech", () => {
  const r = run((t) => (t >= 1000 && t < 3000 ? -10 : -30));
  assert.equal(r.verdict, "end");
});

test("endless talking is cut at maxMs 15000", () => {
  const r = run((t) => (t >= 500 ? -20 : -60), { maxMs: 15000 }, 16000);
  assert.equal(r.verdict, "end");
  assert.equal(r.at, 15000);
});
