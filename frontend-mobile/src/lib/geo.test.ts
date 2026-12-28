import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { destinationParams, pickOnMapParams, readHandoff } from "./destinationHandoff";
import { TimeoutError, usableCoords, withTimeout } from "./geo";

describe("usableCoords", () => {
  it("accepts a normal position", () => {
    expect(usableCoords(32.07, 34.78)).toEqual({ lat: 32.07, lng: 34.78 });
  });
  it("rejects out-of-range, non-finite, missing and null-island positions", () => {
    for (const [lat, lng] of [[91, 0], [0, 181], [NaN, 1], [1, Infinity], [0, 0], [undefined, 1], ["32", "34"]] as const) {
      expect(usableCoords(lat, lng)).toBeNull();
    }
  });
});

describe("withTimeout", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("returns the result when the work finishes in time", async () => {
    await expect(withTimeout(Promise.resolve(7), 1000)).resolves.toBe(7);
  });

  it("rejects with TimeoutError when the work is too slow, and ignores a late result", async () => {
    const slow = new Promise<number>((resolve) => setTimeout(() => resolve(1), 5000));
    const result = withTimeout(slow, 1000);
    const assertion = expect(result).rejects.toBeInstanceOf(TimeoutError);
    await vi.advanceTimersByTimeAsync(1000);
    await assertion;
    await vi.advanceTimersByTimeAsync(5000);
  });

  it("passes the work's own error through", async () => {
    await expect(withTimeout(Promise.reject(new Error("denied")), 1000)).rejects.toThrow("denied");
  });
});

describe("destination hand-off", () => {
  it("round-trips a destination", () => {
    const params = destinationParams({ name: "Sarona", lat: 32.0719, lng: 34.7872 }, 5);
    expect(readHandoff(params)).toEqual({
      kind: "destination",
      key: "dest:32.0719,34.7872,Sarona,5",
      place: { lat: 32.0719, lng: 34.7872 },
      label: "Sarona",
    });
  });

  it("treats a repeat of the same place as a new request through the nonce", () => {
    const place = { name: "Sarona", lat: 32.0719, lng: 34.7872 };
    expect(readHandoff(destinationParams(place, 1))?.key).not.toBe(readHandoff(destinationParams(place, 2))?.key);
  });

  it("reads a request to pick on the map", () => {
    expect(readHandoff(pickOnMapParams(9))).toEqual({ kind: "pick", key: "pick:9" });
  });

  it("ignores missing or invalid coordinates", () => {
    expect(readHandoff({})).toBeNull();
    expect(readHandoff({ destLat: "x", destLng: "34" })).toBeNull();
    expect(readHandoff({ destLat: "95", destLng: "34" })).toBeNull();
    expect(readHandoff({ destLat: "0", destLng: "0" })).toBeNull();
  });
});
