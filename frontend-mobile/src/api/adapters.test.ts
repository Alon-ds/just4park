import { describe, expect, it } from "vitest";
import lotOut from "./__fixtures__/lot-out.json";
import searchV2 from "./__fixtures__/search-v2.json";
import { buildSearchRequest, lotOutToLot, mergeLotDetail, recommendedToLot, searchResponseToLots } from "./adapters";
import { clearLotCache, recallLot, rememberLots } from "./lotCache";

// The fixtures are generated from the backend pydantic models (scripts/gen_mobile_contract_fixtures.py).
describe("searchResponseToLots", () => {
  const lots = searchResponseToLots(searchV2);

  it("maps every recommendation and renames lon to lng", () => {
    expect(lots.map((l) => l.id)).toEqual(["lot-verified-live", "lot-estimated-stale", "lot-unknown-price"]);
    expect(lots[0]).toMatchObject({ name: "Verified live lot", lat: 32.07, lng: 34.78, address: "Example Street 1" });
  });

  it("shows a verified price in shekels and marks estimates", () => {
    expect(lots[0].price).toEqual({ total: 30, currency: "ILS", isEstimated: false });
    expect(lots[1].price).toEqual({ total: 45, currency: "ILS", isEstimated: true });
  });

  it("never invents a price when the tariff is not verified", () => {
    expect(lots[2].price).toBeNull();
  });

  it("reads occupancy from current_occupancy.status and shows it only when live and fresh", () => {
    expect(lots[0].status).toBe("AVAILABLE");
    expect(lots[1].status).toBe("UNKNOWN"); // live but stale
    expect(lots[2].status).toBe("UNKNOWN");
  });

  it("converts journey legs to minutes and keeps walking distance", () => {
    expect(lots[0]).toMatchObject({ driveMinutes: 10, walkMinutes: 4, walkDistanceM: 310 });
    expect(lots[1]).toMatchObject({ driveMinutes: null, walkMinutes: null });
  });

  it("does not claim spot counts or predictions the API does not give", () => {
    expect(lots[0]).toMatchObject({ availableNow: null, capacity: null, predicted: null });
  });

  it("copes with a malformed or empty response", () => {
    expect(searchResponseToLots(null)).toEqual([]);
    expect(searchResponseToLots({ recommendations: "x" })).toEqual([]);
    expect(searchResponseToLots({ recommendations: [{ name: "no id" }, 7] })).toEqual([]);
  });

  it("does not trust a live reading that is old even when it is not flagged stale", () => {
    const base = searchV2.recommendations[0];
    const old = { ...base.current_occupancy, is_stale: false, freshness_minutes: 45 };
    expect(recommendedToLot({ ...base, current_occupancy: old })?.status).toBe("UNKNOWN");
    expect(recommendedToLot({ ...base, current_occupancy: { ...old, freshness_minutes: 5 } })?.status).toBe("AVAILABLE");
    expect(recommendedToLot({ ...base, current_occupancy: { ...old, freshness_minutes: 5, confidence: 0 } })?.status).toBe("UNKNOWN");
  });

  it("treats an exact price with an unverified tariff as unknown", () => {
    const raw = { ...searchV2.recommendations[0], price: { status: "exact", total_agorot: 3000, tariff_confidence: "partial" } };
    expect(recommendedToLot(raw)?.price).toBeNull();
  });
});

describe("lotOutToLot", () => {
  it("maps the lot-by-id response", () => {
    expect(lotOutToLot(lotOut)).toMatchObject({
      id: "lot-verified-live",
      status: "AVAILABLE",
      capacity: 120,
      availableNow: 35,
      price: null,
    });
  });

  it("does not show a stale lot as available", () => {
    expect(lotOutToLot({ ...lotOut, is_stale: true }).status).toBe("UNKNOWN");
  });

  it("rejects a response that is not a lot", () => {
    expect(() => lotOutToLot({ name: "x" })).toThrow();
  });
});

describe("buildSearchRequest", () => {
  it("sends the destination as lat/lon with routing only when an origin is known", () => {
    const withOrigin = buildSearchRequest({
      destination: { lat: 32.07, lng: 34.78 },
      origin: { lat: 32.0, lng: 34.7 },
      durationMinutes: 120,
    });
    expect(withOrigin).toMatchObject({
      destination: { lat: 32.07, lon: 34.78 },
      origin: { lat: 32.0, lon: 34.7 },
      duration_minutes: 120,
      radius_m: 800,
      parking_kind: "public",
      routing_enabled: true,
    });
    const without = buildSearchRequest({ destination: { lat: 32.07, lng: 34.78 }, durationMinutes: 60 });
    expect(without).toMatchObject({ origin: null, routing_enabled: false });
  });
});

describe("lot detail", () => {
  const found = searchResponseToLots(searchV2)[0];

  it("keeps the search price and travel times next to the detail capacity and spots", () => {
    const merged = mergeLotDetail(lotOutToLot(lotOut), found);
    expect(merged).toMatchObject({ capacity: 120, availableNow: 35, driveMinutes: 10, walkMinutes: 4 });
    expect(merged.price).toEqual({ total: 30, currency: "ILS", isEstimated: false });
  });

  it("returns the detail unchanged when the lot was not in a search", () => {
    const detail = lotOutToLot(lotOut);
    expect(mergeLotDetail(detail, undefined)).toBe(detail);
  });

  it("remembers recent search results and forgets the oldest beyond its limit", () => {
    clearLotCache();
    rememberLots([found]);
    expect(recallLot(found.id)).toBe(found);
    rememberLots(Array.from({ length: 60 }, (_, i) => ({ ...found, id: `lot-${i}` })));
    expect(recallLot(found.id)).toBeUndefined();
    expect(recallLot("lot-59")).toBeDefined();
    expect(recallLot("lot-9")).toBeUndefined();
  });
});
