import test from "node:test";
import assert from "node:assert/strict";
import { pickOrigin, ORIGIN_MAX_AGE_MS } from "./origin.ts";

const a = { lat: 1, lng: 1 };
const b = { lat: 2, lng: 2 };

test("a fresh fix wins", () => assert.deepEqual(pickOrigin(a, b, 1000), { origin: a, stale: false }));
test("failed fix keeps a young previous origin", () =>
  assert.deepEqual(pickOrigin(null, b, ORIGIN_MAX_AGE_MS - 1), { origin: b, stale: false }));
test("failed fix drops an old previous origin", () =>
  assert.deepEqual(pickOrigin(null, b, ORIGIN_MAX_AGE_MS), { origin: null, stale: true }));
test("nothing at all", () => assert.deepEqual(pickOrigin(null, null, 0), { origin: null, stale: true }));
