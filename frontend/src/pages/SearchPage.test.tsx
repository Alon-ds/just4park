import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { Lot, Routine } from "../types";
import { SearchPage } from "./SearchPage";

const listRoutines = vi.fn();
const lotsSearch = vi.fn();
const searchEnriched = vi.fn();
const searchListings = vi.fn();
const drivingEta = vi.fn();
const quote = vi.fn();
vi.mock("../api/services", () => ({
  routinesApi: {
    list: () => listRoutines(),
    create: vi.fn(),
    remove: vi.fn(),
  },
  lotsApi: {
    search: (p: unknown) => lotsSearch(p),
    searchEnriched: (p: unknown) => searchEnriched(p),
    drivingEta: (o: unknown, d: unknown, at: string) => drivingEta(o, d, at),
    quote: (body: unknown) => quote(body),
  },
  marketplaceApi: { searchListings: (p: unknown) => searchListings(p) },
}));
vi.mock("../components/Map", () => ({
  Map: ({ onMapClick }: { onMapClick: (lat: number, lon: number) => void }) => (
    <div data-testid="map"><button type="button" onClick={() => onMapClick(32.09, 34.8)}>map destination</button></div>
  ),
  MARKER_COLORS: { AVAILABLE: "", LIMITED: "", FULL: "", UNKNOWN: "", PRIVATE: "" },
}));

const routine: Routine = {
  id: "r1",
  user_id: "u1",
  label: "\u05e2\u05d1\u05d5\u05d3\u05d4",
  destination_lat: 32.0853,
  destination_lon: 34.7818,
  day_of_week: 0, // Sunday
  departure_time: "08:30",
  city: "tel_aviv",
};

describe("SearchPage proactive suggestion", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-29T06:00:00Z")); // Sunday 08:00 Jerusalem
    listRoutines.mockReset().mockResolvedValue([routine]);
    lotsSearch.mockReset().mockResolvedValue({ lots: [], partial_error: null });
    searchEnriched.mockReset().mockResolvedValue({ results: [] });
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset().mockResolvedValue({ arrival_at: "2026-11-29T07:15:00Z", duration_seconds: 4500 });
  });
  afterEach(() => vi.useRealTimers());

  it("shows today's upcoming routine and runs the search with its destination and time", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <SearchPage />
      </MemoryRouter>,
    );
    const card = await screen.findByTestId("suggestion");
    expect(card).toHaveTextContent("\u05d9\u05d5\u05e6\u05d0 \u05d4\u05d9\u05d5\u05dd \u05d1-08:30 \u05dc\u05e2\u05d1\u05d5\u05d3\u05d4");
    await user.click(screen.getByRole("button", { name: he.search.suggestion.action }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    expect(lotsSearch.mock.calls[0][0]).toMatchObject({
      lat: 32.0853,
      lon: 34.7818,
      at: "2026-11-29T06:30:00.000Z",
    });
    expect(searchListings.mock.calls[0][0]).toMatchObject({ start_at: "2026-11-29T06:30:00.000Z" });
  });

  it("shows no card when the routine is on another day", async () => {
    listRoutines.mockResolvedValue([{ ...routine, day_of_week: 2 }]);
    render(
      <MemoryRouter>
        <SearchPage />
      </MemoryRouter>,
    );
    await waitFor(() => expect(listRoutines).toHaveBeenCalled());
    expect(screen.queryByTestId("suggestion")).not.toBeInTheDocument();
  });

  it("passes the chosen start time as `at` on a manual search", async () => {
    listRoutines.mockResolvedValue([]);
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <SearchPage />
      </MemoryRouter>,
    );
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalled());
    expect(lotsSearch.mock.calls[0][0].at).toBe("2026-11-29T06:30:00.000Z"); // now + 30 min
  });

  it("does not call parking APIs while typing and searches with selected destination coordinates", async () => {
    listRoutines.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
    await user.type(input, "ichilov");
    expect(lotsSearch).not.toHaveBeenCalled();
    expect(searchListings).not.toHaveBeenCalled();
    await user.click(screen.getAllByRole("option", { name: /\u05d1\u05d9\u05ea \u05d7\u05d5\u05dc\u05d9\u05dd \u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1/ })[0]);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledOnce());
    expect(lotsSearch.mock.calls[0][0]).toMatchObject({ lat: 32.080381, lon: 34.790155 });
  });

  it("ignores a pending search response after the map destination changes", async () => {
    listRoutines.mockResolvedValue([]);
    let resolveLots!: (value: unknown) => void;
    lotsSearch.mockReturnValue(new Promise((resolve) => { resolveLots = resolve; }));
    searchListings.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await user.click(screen.getByRole("button", { name: "map destination" }));
    await act(async () => resolveLots({ lots: [{
      id: "stale-lot", name: "Stale result", lat: 32.07, lon: 34.77, city: "tel_aviv",
      status: "AVAILABLE", source: "live", freshness_minutes: 1, is_stale: false,
      confidence: 1, distance_m: 10, score: 1, tariff_day: null, tariff_night: null,
    }], partial_error: null }));
    expect(screen.queryByText("Stale result")).not.toBeInTheDocument();
  });

  it("ignores a previous search response after the destination changes", async () => {
    listRoutines.mockResolvedValue([]);
    let resolveOld!: (value: { lots: Lot[]; partial_error: null }) => void;
    lotsSearch.mockReturnValueOnce(new Promise((resolve) => { resolveOld = resolve; }));
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
    await user.type(input, "ichilov");
    await user.click(screen.getAllByRole("option", { name: /\u05d1\u05d9\u05ea \u05d7\u05d5\u05dc\u05d9\u05dd \u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1/ })[0]);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(2));
    const oldLot: Lot = {
      id: "old-lot", name: "Old result", lat: 32.07, lon: 34.77, city: "tel_aviv",
      status: "AVAILABLE", source: "live", freshness_minutes: 1, is_stale: false,
      confidence: 1, distance_m: 100, score: 10, tariff_day: null, tariff_night: null,
    };
    await act(async () => { resolveOld({ lots: [oldLot], partial_error: null }); });
    expect(screen.queryByText("Old result")).not.toBeInTheDocument();
    expect(lotsSearch.mock.calls[1][0]).toMatchObject({ lat: 32.080381, lon: 34.790155 });
  });

  it("adjusts exitAt when suggestion arrival would fall after the current exit time", async () => {
    // departure = 08:30 Jerusalem (now+30min), default exit = 10:30 Jerusalem (now+2.5h)
    // Routine at 11:00 Jerusalem is later than current exit 10:30 → stale-closure bug would
    // reject with "exit before arrival"; the fix must bump exit to arrival + 2h.
    listRoutines.mockResolvedValue([{ ...routine, departure_time: "11:00" }]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await screen.findByTestId("suggestion");
    await user.click(screen.getByRole("button", { name: he.search.suggestion.action }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledOnce());
    // Arrival is the suggestion time; exit should be arrival + at-least-2h (not the old exitAt).
    const { at: arrival, end_at: exit } = {
      at: lotsSearch.mock.calls[0][0].at,
      end_at: searchListings.mock.calls[0][0].end_at,
    };
    expect(arrival).toBe("2026-11-29T09:00:00.000Z"); // 11:00 Jerusalem UTC
    const durationMs = new Date(exit).getTime() - new Date(arrival).getTime();
    expect(durationMs).toBeGreaterThanOrEqual(2 * 3600_000);
    // No error must be shown.
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("does not fire a concurrent search when busy", async () => {
    let resolveLots!: (v: unknown) => void;
    lotsSearch.mockReturnValue(new Promise((r) => { resolveLots = r; }));
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    // Wait for the suggestion card to appear (routines loaded).
    const card = await screen.findByTestId("suggestion");
    const actionBtn = within(card).getByRole("button", { name: he.search.suggestion.action });
    // Start a hanging search via the submit button.
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledOnce());
    // Clicking the suggestion action while busy must be a no-op (busy guard).
    await user.click(actionBtn);
    expect(lotsSearch).toHaveBeenCalledOnce();
    resolveLots({ lots: [], partial_error: null });
  });
});

describe("SearchPage redesigned form", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T14:00:00Z"));
    listRoutines.mockReset().mockResolvedValue([]);
    lotsSearch.mockReset().mockResolvedValue({ lots: [], partial_error: null });
    searchEnriched.mockReset().mockResolvedValue({ results: [] });
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset();
    quote.mockReset().mockResolvedValue({ totalAgorot: 2500, calculationStatus: "exact" });
  });
  afterEach(() => vi.useRealTimers());

  it("uses the private-car compatibility default for both API calls", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalled());
    expect(lotsSearch.mock.calls[0][0].vehicle_type).toBe("car");
    expect(searchListings.mock.calls[0][0].vehicle_type).toBe("car");
  });

  it("shows error without calling API when exit time is before arrival time", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    // Set exit time earlier than the default arrival
    const exitInput = screen.getByLabelText(new RegExp(he.arrivalTime.exit));
    await user.clear(exitInput);
    await user.type(exitInput, "2026-12-02T14:00");
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    expect(await screen.findByRole("alert")).toHaveTextContent(new RegExp(he.search.exitTimeBeforeArrival.slice(0, 10)));
    expect(lotsSearch).not.toHaveBeenCalled();
  });

  it("limits public lots display to top 3", async () => {
    const lots: Lot[] = Array.from({ length: 5 }, (_, i) => ({
      id: `lot${i}`, name: `Lot ${i}`, lat: 32.07, lon: 34.77, city: "tel_aviv",
      status: "AVAILABLE" as const, source: "live", freshness_minutes: 1,
      is_stale: false, confidence: 1, distance_m: i * 100, score: 10 - i,
      tariff_day: null, tariff_night: null,
    }));
    lotsSearch.mockResolvedValue({ lots, partial_error: null });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getAllByTestId("lot-card")).toHaveLength(3));
  });

  it("calculates a price for a displayed public lot using the selected time range", async () => {
    lotsSearch.mockResolvedValue({
      lots: [{
        id: "lot1", name: "Lot 1", lat: 32.07, lon: 34.77, city: "tel_aviv",
        status: "AVAILABLE", source: "live", freshness_minutes: 1, is_stale: false,
        confidence: 1, distance_m: 10, score: 1, tariff_day: 10, tariff_night: 5,
      }],
      partial_error: null,
    });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    const priceButton = await screen.findByRole("button", { name: he.search.calculatePrice });
    await user.click(priceButton);
    await waitFor(() => expect(quote).toHaveBeenCalledWith(expect.objectContaining({ lotOrListingId: "lot1" })));
    expect(await screen.findByTestId("price-quote-lot1")).toHaveTextContent("25.00");
  });

  it("discards a pending quote when the search time range changes", async () => {
    let resolveQuote!: (value: unknown) => void;
    lotsSearch.mockResolvedValue({
      lots: [{
        id: "lot1", name: "Lot 1", lat: 32.07, lon: 34.77, city: "tel_aviv",
        status: "AVAILABLE", source: "live", freshness_minutes: 1, is_stale: false,
        confidence: 1, distance_m: 10, score: 1, tariff_day: 10, tariff_night: 5,
      }],
      partial_error: null,
    });
    quote.mockReturnValue(new Promise((resolve) => { resolveQuote = resolve; }));
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await user.click(await screen.findByRole("button", { name: he.search.calculatePrice }));
    const exitInput = screen.getByLabelText(new RegExp(he.arrivalTime.exit));
    await user.clear(exitInput);
    await user.type(exitInput, "2026-12-02T19:00");
    await act(async () => resolveQuote({ totalAgorot: 2500, calculationStatus: "exact" }));
    expect(screen.queryByTestId("price-quote-lot1")).not.toBeInTheDocument();
  });

  it("invalidates a pending search when the time range changes", async () => {
    let resolveLots!: (value: unknown) => void;
    lotsSearch.mockReturnValue(new Promise((resolve) => { resolveLots = resolve; }));
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledOnce());
    const exitInput = screen.getByLabelText(new RegExp(he.arrivalTime.exit));
    await user.clear(exitInput);
    await user.type(exitInput, "2026-12-02T19:00");
    await act(async () => resolveLots({ lots: [{
      id: "stale-time-lot", name: "Stale time result", lat: 32.07, lon: 34.77, city: "tel_aviv",
      status: "AVAILABLE", source: "live", freshness_minutes: 1, is_stale: false,
      confidence: 1, distance_m: 10, score: 1, tariff_day: null, tariff_night: null,
    }], partial_error: null }));
    expect(screen.queryByText("Stale time result")).not.toBeInTheDocument();
  });
  it("does not render or warn about private listings when searching public parking", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("radio", { name: he.parkingKind.public }));
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledOnce());
    expect(searchListings).not.toHaveBeenCalled();
    expect(screen.queryByText(he.search.listingsHeading)).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("does not render or warn about public lots when searching private parking", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("radio", { name: he.parkingKind.private }));
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
    expect(lotsSearch).not.toHaveBeenCalled();
    expect(screen.queryByText(he.search.topLotsHeading)).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("restore automatic arrival resets to departure rather than keeping the manual time", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    const arrival = screen.getByLabelText(he.arrivalTime.arrival) as HTMLInputElement;
    const departure = screen.getAllByLabelText(he.arrivalTime.departure)[0] as HTMLInputElement;
    const automaticValue = departure.value;
    fireEvent.change(arrival, { target: { value: "2026-12-02T18:00" } });
    expect(arrival.value).toBe("2026-12-02T18:00");
    await user.click(screen.getByRole("button", { name: he.arrivalTime.restoreAuto }));
    expect(arrival.value).toBe(automaticValue);
  });

  it("rejects an unresolved typed destination instead of searching an unrelated location", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    fireEvent.change(screen.getByPlaceholderText(he.search.addressPlaceholder), { target: { value: "unknown destination" } });
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    expect(screen.getByRole("alert")).toHaveTextContent(he.search.chooseSuggestedDestination);
    expect(lotsSearch).not.toHaveBeenCalled();
    expect(searchListings).not.toHaveBeenCalled();
  });

  it.each(["public", "private"] as const)("reports total failure when the only requested source fails: %s", async (kind) => {
    const user = userEvent.setup();
    lotsSearch.mockRejectedValue(new Error("offline"));
    searchListings.mockRejectedValue(new Error("offline"));
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("radio", { name: he.parkingKind[kind] }));
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    expect(await screen.findByRole("alert")).toHaveTextContent(he.search.bothFailed);
  });

  it("rejects an empty arrival time before calling either API", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    fireEvent.change(screen.getByLabelText(he.arrivalTime.arrival), { target: { value: "" } });
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    expect(await screen.findByRole("alert")).toHaveTextContent(he.search.invalidRange);
    expect(lotsSearch).not.toHaveBeenCalled();
    expect(searchListings).not.toHaveBeenCalled();
  });

  it("fills arrival from a traffic route and allows a manual override", async () => {
    listRoutines.mockResolvedValue([]);
    drivingEta.mockResolvedValue({ arrival_at: "2026-12-02T15:15:00Z", duration_seconds: 2700 });
    const user = userEvent.setup();
    const original = navigator.geolocation;
    const getCurrentPosition = vi.fn((success: PositionCallback) => success({
      coords: { latitude: 31.9, longitude: 34.8 },
    } as GeolocationPosition));
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: { getCurrentPosition },
    });
    try {
      render(<MemoryRouter><SearchPage /></MemoryRouter>);
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(drivingEta).toHaveBeenCalled());
      expect(getCurrentPosition).toHaveBeenCalledWith(expect.any(Function), expect.any(Function), expect.objectContaining({ maximumAge: 0 }));
      expect(drivingEta.mock.calls[0][2]).toBe("2026-12-02T14:30:00.000Z");
      const arrival = screen.getByLabelText(he.arrivalTime.arrival);
      await waitFor(() => expect(arrival).toHaveValue("2026-12-02T17:15"));
      await user.clear(arrival);
      await user.type(arrival, "2026-12-02T18:00");
      expect(arrival).toHaveValue("2026-12-02T18:00");
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(drivingEta).toHaveBeenCalledTimes(2));
      expect(getCurrentPosition).toHaveBeenCalledTimes(2);
      expect(arrival).toHaveValue("2026-12-02T18:00");
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });

  it("ignores a route response after the destination changes", async () => {
    listRoutines.mockResolvedValue([]);
    let resolveRoute!: (value: unknown) => void;
    drivingEta.mockReturnValue(new Promise((resolve) => { resolveRoute = resolve; }));
    const original = navigator.geolocation;
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: { getCurrentPosition: (success: PositionCallback) => success({
        coords: { latitude: 31.9, longitude: 34.8 },
      } as GeolocationPosition) },
    });
    try {
      const user = userEvent.setup();
      render(<MemoryRouter><SearchPage /></MemoryRouter>);
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
      const arrival = screen.getByLabelText(he.arrivalTime.arrival) as HTMLInputElement;
      const beforeDestinationChange = arrival.value;
      await user.type(screen.getByPlaceholderText(he.search.addressPlaceholder), "ichilov");
      await act(async () => resolveRoute({ arrival_at: "2026-12-02T17:15:00Z", duration_seconds: 2700 }));
      expect(arrival).toHaveValue(beforeDestinationChange);
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });

  it("does not request a route when current location is denied", async () => {
    listRoutines.mockResolvedValue([]);
    const original = navigator.geolocation;
    const getCurrentPosition = vi.fn((_success: PositionCallback, error: PositionErrorCallback) =>
      error({ code: 1, message: "Permission denied" } as GeolocationPositionError));
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: { getCurrentPosition },
    });
    try {
      render(<MemoryRouter><SearchPage /></MemoryRouter>);
      await userEvent.setup().click(screen.getByRole("button", { name: he.search.calculateArrival }));
      expect(await screen.findByRole("status")).toHaveTextContent(he.search.locationUnavailable);
      expect(getCurrentPosition).toHaveBeenCalledTimes(1);
      expect(drivingEta).not.toHaveBeenCalled();
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });
});

describe("Enrichment integration", () => {
  const baseLot: Lot = {
    id: "lot1", name: "Lot 1", lat: 32.07, lon: 34.77, city: "tel_aviv",
    status: "AVAILABLE" as const, source: "live", freshness_minutes: 1,
    is_stale: false, confidence: 1, distance_m: 10, score: 1,
    tariff_day: 10, tariff_night: 5,
  };

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-06T10:00:00Z"));
    listRoutines.mockReset().mockResolvedValue([]);
    lotsSearch.mockReset().mockResolvedValue({ lots: [baseLot], partial_error: null });
    searchEnriched.mockReset();
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset();
    quote.mockReset().mockResolvedValue({ totalAgorot: 2500, calculationStatus: "exact" });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("calls searchEnriched after a successful lot search", async () => {
    searchEnriched.mockResolvedValue({
      results: [{ lot: baseLot, walking: { duration_seconds: 300, arrival_at: "2026-12-06T10:05:00Z" }, price: { total_agorot: 2000, status: "exact", tariff_source: "municipality_gis", reason: null } }],
    });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(searchEnriched).toHaveBeenCalledTimes(1));
  });

  it("renders gracefully when enrichment provider fails", async () => {
    searchEnriched.mockRejectedValue(new Error("Service unavailable"));
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getByTestId("lot-card")).toBeInTheDocument());
    expect(searchEnriched).toHaveBeenCalledTimes(1);
  });

  it("does not call searchEnriched when no lots are returned", async () => {
    lotsSearch.mockResolvedValue({ lots: [], partial_error: null });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    expect(searchEnriched).not.toHaveBeenCalled();
  });

  it("ignores stale enrichment after a new search for the same lot", async () => {
    let resolveOld!: (value: unknown) => void;
    searchEnriched.mockImplementationOnce(() => new Promise((resolve) => { resolveOld = resolve; }));
    searchEnriched.mockResolvedValue({ results: [] });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(searchEnriched).toHaveBeenCalledTimes(1));
    fireEvent.change(screen.getByLabelText(he.search.radius), { target: { value: "900" } });
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(searchEnriched).toHaveBeenCalledTimes(2));
    await act(async () => resolveOld({ results: [{ lot: baseLot, walking: { duration_seconds: 300, arrival_at: "2026-12-06T10:05:00Z" }, price: null }] }));
    expect(screen.getByTestId("lot-card")).toBeInTheDocument();
    expect(screen.queryByTestId("walking-eta")).not.toBeInTheDocument();
  });
});
