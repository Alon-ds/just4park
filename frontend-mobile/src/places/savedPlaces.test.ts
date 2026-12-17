import { describe, expect, it } from "vitest";
import fixture from "@/api/__fixtures__/saved-places.json";
import { savedPlaceFromResponse, savedPlacesFromResponse } from "@/api/adapters";
import { coordinateAddress, formatStreetAddress, MAX_PLACE_ADDRESS, placeBody, splitPlaces, validatePlace, type PlaceInput } from "./savedPlaces";

const input = (over: Partial<PlaceInput> = {}): PlaceInput => ({ slot: null, name: "Gym", address: "", lat: 32.07, lng: 34.78, ...over });

// The fixture is generated from the backend SavedLocationOut model (scripts/gen_mobile_contract_fixtures.py).
describe("saved places adapter", () => {
  const places = savedPlacesFromResponse(fixture);

  it("maps the places, renames lon to lng and keeps the server order", () => {
    expect(places.map((p) => p.name)).toEqual(["My home", "My work", "Gym"]);
    expect(places[0]).toMatchObject({ slot: "home", address: "Home Street 1", lat: 32.08, lng: 34.78 });
    expect(places[1].address).toBe("");
    expect(places[2].slot).toBeNull();
  });

  it("treats an unknown slot as an extra place and skips broken entries", () => {
    expect(savedPlaceFromResponse({ ...fixture[0], slot: "school" })?.slot).toBeNull();
    expect(savedPlacesFromResponse([{ id: "x" }, 3, { ...fixture[0], lat: "n/a" }])).toEqual([]);
    expect(savedPlacesFromResponse(null)).toEqual([]);
  });

  it("splits home, work and the extra places", () => {
    const { home, work, others } = splitPlaces(places);
    expect(home?.name).toBe("My home");
    expect(work?.name).toBe("My work");
    expect(others.map((p) => p.name)).toEqual(["Gym"]);
    expect(splitPlaces([])).toEqual({ home: null, work: null, others: [] });
  });
});

describe("validatePlace", () => {
  it("accepts a normal place", () => {
    expect(validatePlace(input())).toBeNull();
  });
  it("rejects an empty, blank or too long name", () => {
    expect(validatePlace(input({ name: "" }))).toBe("name");
    expect(validatePlace(input({ name: "   " }))).toBe("name");
    expect(validatePlace(input({ name: "x".repeat(121) }))).toBe("name");
    expect(validatePlace(input({ name: "x".repeat(120) }))).toBeNull();
  });
  it("rejects positions that are not real", () => {
    expect(validatePlace(input({ lat: 95 }))).toBe("coords");
    expect(validatePlace(input({ lat: 0, lng: 0 }))).toBe("coords");
    expect(validatePlace(input({ lng: Number.NaN }))).toBe("coords");
  });
});

describe("placeBody", () => {
  it("trims, renames lng to lon and keeps the slot", () => {
    expect(placeBody(input({ slot: "home", name: "  My home ", address: " Street 1 " }))).toEqual({
      slot: "home", name: "My home", address: "Street 1", lat: 32.07, lon: 34.78,
    });
  });
  it("cuts an address that is too long for the server", () => {
    expect(placeBody(input({ address: "a".repeat(400) })).address).toHaveLength(MAX_PLACE_ADDRESS);
  });
});

describe("coordinateAddress", () => {
  it("shows five decimals", () => {
    expect(coordinateAddress(32.0719, 34.7872)).toBe("32.07190, 34.78720");
  });
});

describe("formatStreetAddress", () => {
  it("joins street, number and city", () => {
    expect(formatStreetAddress({ street: "Dizengoff", streetNumber: "10", city: "Tel Aviv" })).toBe("Dizengoff 10, Tel Aviv");
  });

  it("falls back to the district and to a numeric place name for the house number", () => {
    expect(formatStreetAddress({ street: "Allenby", name: "7", district: "Center" })).toBe("Allenby 7, Center");
  });

  it("ignores a place name that is not a house number", () => {
    expect(formatStreetAddress({ street: "Allenby", name: "Some Mall", city: "Tel Aviv" })).toBe("Allenby, Tel Aviv");
  });

  it("returns null without a street, so the coordinates stay", () => {
    expect(formatStreetAddress({ name: "12", city: "Tel Aviv" })).toBeNull();
    expect(formatStreetAddress({ street: "  " })).toBeNull();
    expect(formatStreetAddress(null)).toBeNull();
  });

  it("stays within the address limit the server enforces", () => {
    expect(formatStreetAddress({ street: "x".repeat(400) })!.length).toBe(MAX_PLACE_ADDRESS);
  });
});
