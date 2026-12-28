import { describe, expect, it } from "vitest";
import appeals from "./__fixtures__/appeals-list.json";
import savedLotsFixture from "./__fixtures__/saved-lots.json";
import bookings from "./__fixtures__/bookings-mine.json";
import { appealsFromResponse, bookingsFromResponse, canNavigateToBooking, isActiveBooking, savedLotsFromResponse, splitBookings } from "./adapters";
import { formatDate, formatShekels, formatStay } from "@/lib/format";

// Fixtures are generated from the backend models (scripts/gen_mobile_contract_fixtures.py).
describe("bookingsFromResponse", () => {
  const list = bookingsFromResponse(bookings);

  it("maps every booking and converts the decimal string total", () => {
    expect(list).toHaveLength(3);
    expect(list[0]).toMatchObject({
      id: "00000000-0000-4000-8000-000000000001",
      status: "confirmed",
      paymentStatus: "paid",
      total: 45,
      navLat: 32.07,
      navLng: 34.78,
      groupId: null,
    });
    expect(list[1].groupId).toBe("00000000-0000-4000-8000-0000000002ff");
  });

  it("splits active from past, soonest active first and newest past first", () => {
    const { active, past } = splitBookings(list);
    expect(active.map((b) => b.status)).toEqual(["confirmed"]);
    expect(past.map((b) => b.status)).toEqual(["cancelled", "completed"]);
  });

  it("only offers navigation for a confirmed or running booking", () => {
    expect(list.map(canNavigateToBooking)).toEqual([true, false, false]);
    expect(isActiveBooking({ ...list[0], status: "held" })).toBe(true);
    expect(canNavigateToBooking({ ...list[0], status: "held" })).toBe(false);
  });

  it("skips malformed entries and tolerates a bad response", () => {
    expect(bookingsFromResponse(null)).toEqual([]);
    expect(bookingsFromResponse([{ id: "x" }, 4, { ...bookings[0], nav_lat: "n/a" }])).toEqual([]);
    expect(bookingsFromResponse([{ ...bookings[0], total: "oops" }])[0].total).toBeNull();
  });
});

describe("appealsFromResponse", () => {
  it("maps the summary fields and lists the newest first", () => {
    const list = appealsFromResponse([...appeals].reverse());
    expect(list).toHaveLength(3);
    expect(list[1]).toMatchObject({ status: "drafted", ticketNumber: "12345678", authority: "tel_aviv", violationDate: "2026-11-28" });
    const submitted = list.find((a) => a.status === "submitted_by_user");
    expect(submitted?.submissionReference).toBe("REF-1");
    expect(list.find((a) => a.status === "uploaded")?.ticketNumber).toBeNull();
  });

  it("skips malformed entries", () => {
    expect(appealsFromResponse("x")).toEqual([]);
    expect(appealsFromResponse([{ status: "uploaded" }])).toEqual([]);
  });
});

describe("formatting", () => {
  it("shows a same-day stay in Israel time", () => {
    // 06:00Z is 08:00 in Israel in December.
    expect(formatStay("2026-12-20T06:00:00Z", "2026-12-20T14:00:00Z")).toMatch(/08:00 – 16:00$/);
  });

  it("shows both days when the stay crosses midnight", () => {
    const text = formatStay("2026-12-20T20:00:00Z", "2026-12-21T04:00:00Z");
    expect(text).toMatch(/22:00/);
    expect(text).toMatch(/06:00/);
    expect(text.split("–")).toHaveLength(2);
  });

  it("handles bad dates and amounts", () => {
    expect(formatStay("nope", "2026-12-20T14:00:00Z")).toBe("—");
    expect(formatDate("nope")).toBe("—");
    expect(formatDate("2026-11-28")).toMatch(/2026/);
    expect(formatShekels(45)).toBe("45 ₪");
    expect(formatShekels(45.5)).toBe("45.50 ₪");
    expect(formatShekels(null)).toBe("—");
  });
});

describe("savedLotsFromResponse", () => {
  it("maps the saved lots, renames lon to lng and lists the newest first", () => {
    const list = savedLotsFromResponse([...savedLotsFixture].reverse());
    expect(list.map((l) => l.lotId)).toEqual(["lot-2", "lot-1"]);
    expect(list[0]).toMatchObject({ name: "Saved lot two", lat: 32.072, lng: 34.78, address: "Example Street 2" });
    expect(list[1].address).toBeNull();
  });

  it("skips malformed entries", () => {
    expect(savedLotsFromResponse(null)).toEqual([]);
    expect(savedLotsFromResponse([{ lot_id: "x" }, 3, { ...savedLotsFixture[0], lat: "n/a" }])).toEqual([]);
  });
});

