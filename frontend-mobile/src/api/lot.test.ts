import test from "node:test";
import assert from "node:assert/strict";
import { priceHint, toLot } from "./lot.ts";
import { he } from "../i18n/he.ts";

const raw = {
  lot_id: "x", name: "חניון", address: null, lat: 32, lon: 34, distance_m: 100,
  price: { total_agorot: 2400, status: "estimated" as const },
};

test("a demo lot stays marked and its price is not called an estimate", () => {
  const lot = toLot({ ...raw, is_demo: true }, "public");
  assert.equal(lot.isDemo, true);
  assert.equal(priceHint(lot), he.lot.demoPrice);
});

test("a real lot is not marked", () => {
  const lot = toLot(raw, "public");
  assert.equal(lot.isDemo, false);
  assert.equal(priceHint(lot), he.lot.estimated);
});
