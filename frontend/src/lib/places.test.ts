import { describe, expect, it } from "vitest";
import { filterPlaces, PLACES } from "./places";

describe("filterPlaces", () => {
  it("matches a Hebrew substring of a place name", () => {
    // "\u05d3\u05d9\u05d6\u05e0" is the Hebrew substring "dizn" from "Dizengoff".
    const results = filterPlaces("\u05d3\u05d9\u05d6\u05e0");
    expect(results.some((p) => p.id === "dizengoff")).toBe(true);
  });

  it("returns an empty array when nothing matches", () => {
    expect(filterPlaces("xyzxyz")).toHaveLength(0);
  });

  it("returns all places for an empty query", () => {
    expect(filterPlaces("")).toHaveLength(22);
    expect(filterPlaces("")).toEqual(PLACES);
  });

  it("contains all seven original places without changing their ids", () => {
    expect(PLACES.map((place) => place.id).slice(0, 7)).toEqual([
      "dizengoff", "rabin", "habima", "carmel", "sarona", "jaffa", "hatachana",
    ]);
  });

  it.each([
    ["\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1", "ichilov"],
    ["\u05e8\u05de\u05ea \u05d4\u05d7\u05d9\u05d9\u05dc", "barzel-20"],
    ["\u05e2\u05d6\u05e8\u05d9\u05d0\u05dc\u05d9", "azrieli"],
    ["\u05d1\u05dc\u05d5\u05de\u05e4\u05d9\u05dc\u05d3", "blumfield"],
    ["ichilov", "ichilov"],
    ["azrieli", "azrieli"],
  ])("matches aliases and English query %s to %s", (query, id) => {
    expect(filterPlaces(query).map((place) => place.id)).toContain(id);
  });

  it("does not duplicate a place when the query matches its name and alias", () => {
    expect(filterPlaces("\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1").filter((p) => p.id === "ichilov"))
      .toHaveLength(1);
  });
});
