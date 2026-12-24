import test from "node:test";
import assert from "node:assert/strict";
import { sanitizeForLog } from "./sanitize.ts";

test("removes input fields at any depth", () => {
  const out = sanitizeForLog({ error: { detail: [{ loc: ["body"], input: "secret", msg: "x" }], input: "s2" } });
  assert.equal(JSON.stringify(out).includes("secret"), false);
  assert.equal(JSON.stringify(out).includes("s2"), false);
  assert.equal(JSON.stringify(out).includes('"msg":"x"'), true);
});
test("non objects pass through", () => {
  assert.equal(sanitizeForLog("a"), "a");
  assert.equal(sanitizeForLog(undefined), undefined);
});
