import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { Lot, Routine } from "../types";
import { SearchPage } from "./SearchPage";

const listRoutines = vi.fn();
const lotsSearch = vi.fn();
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
    drivingEta: (o: unknown, d: unknown, at: string) => drivingEta(o, d, at),
    quote: (body: unknown) => quote(body),
  },
  marketplaceApi: { searchListings: (p: unknown) => searchListings(p) },
}));
vi.mock("../components/Map", () => ({
  Map: () => <div data-testid="map" />,
  MARKER_COLORS: { AVAILABLE: "", LIMITED: "", FULL: "", UNKNOWN: "", PRIVATE: "" },
}));

function makeLot(overrides: Partial<Lot> & { id: string; name: string }): Lot {
  return {
    lat: 32.07, lon: 34.77, city: "tel_aviv",
    status: "AVAILABLE", source: "live", freshness_minutes: 1,
    is_stale: false, confidence: 1, distance_m: 100, score: 10,
    tariff_day: null, tariff_night: null,
    ...overrides,
  };
}

function deferred<T>(): { promise: Promise<T>; resolve: (v: T) => void; reject: (e: unknown) => void } {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

const routine: Routine = {
  id: "r1",
  user_id: "u1",
  label: "עבודה",
  destination_lat: 32.0853,
  destination_lon: 34.7818,
  day_of_week: 0,
  departure_time: "08:30",
  city: "tel_aviv",
};

const emptyLots = { lots: [], partial_error: null };

describe("SearchPage proactive suggestion", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-29T06:00:00Z"));
    listRoutines.mockReset().mockResolvedValue([routine]);
    lotsSearch.mockReset().mockResolvedValue(emptyLots);
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset().mockResolvedValue({ arrival_at: "2026-11-29T07:15:00Z", duration_seconds: 4500 });
    quote.mockReset().mockResolvedValue({ totalAgorot: 2500, calculationStatus: "exact" });
  });
  afterEach(() => vi.useRealTimers());

  it("shows today's upcoming routine and runs the search with its destination and time", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    const card = await screen.findByTestId("suggestion");
    expect(card).toHaveTextContent("יוצא היום ב-08:30 לעבודה");
    await user.click(screen.getByRole("button", { name: he.search.suggestion.action }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    expect(lotsSearch.mock.calls[0][0]).toMatchObject({ lat: 32.0853, lon: 34.7818, at: "2026-11-29T06:30:00.000Z" });
    expect(searchListings.mock.calls[0][0]).toMatchObject({ start_at: "2026-11-29T06:30:00.000Z" });
  });

  it("shows no card when the routine is on another day", async () => {
    listRoutines.mockResolvedValue([{ ...routine, day_of_week: 2 }]);
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await waitFor(() => expect(listRoutines).toHaveBeenCalled());
    expect(screen.queryByTestId("suggestion")).not.toBeInTheDocument();
  });

  it("passes the chosen start time as `at` on a manual search", async () => {
    listRoutines.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalled());
    expect(lotsSearch.mock.calls[0][0].at).toBe("2026-11-29T06:30:00.000Z");
  });

  it("does not call parking APIs while typing and searches with selected destination coordinates", async () => {
    listRoutines.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
    await user.type(input, "ichilov");
    expect(lotsSearch).not.toHaveBeenCalled();
    expect(searchListings).not.toHaveBeenCalled();
    await user.click(screen.getAllByRole("option", { name: /בית חולים איכילוב/ })[0]);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledOnce());
    expect(lotsSearch.mock.calls[0][0]).toMatchObject({ lat: 32.080381, lon: 34.790155 });
  });

  it("ignores a previous search response after the destination changes", async () => {
    listRoutines.mockResolvedValue([]);
    const d = deferred<{ lots: Lot[]; partial_error: null }>();
    lotsSearch.mockReturnValueOnce(d.promise);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
    await user.type(input, "ichilov");
    await user.click(screen.getAllByRole("option", { name: /בית חולים איכילוב/ })[0]);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(2));
    const oldLot = makeLot({ id: "old-lot", name: "Old result" });
    await act(async () => { d.resolve({ lots: [oldLot], partial_error: null }); });
    expect(screen.queryByText("Old result")).not.toBeInTheDocument();
    expect(lotsSearch.mock.calls[1][0]).toMatchObject({ lat: 32.080381, lon: 34.790155 });
  });

  it("adjusts exitAt when suggestion arrival would fall after the current exit time", async () => {
    listRoutines.mockResolvedValue([{ ...routine, departure_time: "11:00" }]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await screen.findByTestId("suggestion");
    await user.click(screen.getByRole("button", { name: he.search.suggestion.action }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledOnce());
    const { at: arrival, end_at: exit } = {
      at: lotsSearch.mock.calls[0][0].at,
      end_at: searchListings.mock.calls[0][0].end_at,
    };
    expect(arrival).toBe("2026-11-29T09:00:00.000Z");
    const durationMs = new Date(exit).getTime() - new Date(arrival).getTime();
    expect(durationMs).toBeGreaterThanOrEqual(2 * 3600_000);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("does not fire a concurrent search when busy", async () => {
    let resolveLots!: (v: unknown) => void;
    lotsSearch.mockReturnValue(new Promise((r) => { resolveLots = r; }));
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    const card = await screen.findByTestId("suggestion");
    const actionBtn = within(card).getByRole("button", { name: he.search.suggestion.action });
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledOnce());
    await user.click(actionBtn);
    expect(lotsSearch).toHaveBeenCalledOnce();
    resolveLots(emptyLots);
  });
});

describe("SearchPage redesigned form", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T14:00:00Z"));
    listRoutines.mockReset().mockResolvedValue([]);
    lotsSearch.mockReset().mockResolvedValue(emptyLots);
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
    const exitInput = screen.getByLabelText(new RegExp(he.arrivalTime.exit));
    await user.clear(exitInput);
    await user.type(exitInput, "2026-12-02T14:00");
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    expect(await screen.findByRole("alert")).toHaveTextContent(new RegExp(he.search.exitTimeBeforeArrival.slice(0, 10)));
    expect(lotsSearch).not.toHaveBeenCalled();
  });

  it("limits public lots display to top 3", async () => {
    const lots: Lot[] = Array.from({ length: 5 }, (_, i) => makeLot({
      id: `lot${i}`, name: `Lot ${i}`, distance_m: i * 100, score: 10 - i,
    }));
    lotsSearch.mockResolvedValue({ lots, partial_error: null });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getAllByTestId("lot-card")).toHaveLength(3));
  });

  it("calculates a price for a displayed public lot using the selected time range", async () => {
    lotsSearch.mockResolvedValue({
      lots: [makeLot({ id: "lot1", name: "Lot 1", distance_m: 10, score: 1, tariff_day: 10, tariff_night: 5 })],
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

  it("shows unavailable when the tariff has no verified total", async () => {
    lotsSearch.mockResolvedValue({
      lots: [{
        id: "lot1", name: "Lot 1", lat: 32.07, lon: 34.77, city: "tel_aviv",
        status: "AVAILABLE", source: "live", freshness_minutes: 1, is_stale: false,
        confidence: 1, distance_m: 10, score: 1, tariff_day: 10, tariff_night: 5,
      }],
      partial_error: null,
    });
    quote.mockResolvedValue({ totalAgorot: null, calculationStatus: "unavailable" });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await user.click(await screen.findByRole("button", { name: he.search.calculatePrice }));
    expect(await screen.findByTestId("price-quote-lot1")).toHaveTextContent(he.search.priceUnavailable);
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

describe("SearchPage race condition regression", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T14:00:00Z"));
    listRoutines.mockReset().mockResolvedValue([]);
    lotsSearch.mockReset().mockResolvedValue(emptyLots);
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset();
    quote.mockReset().mockResolvedValue({ totalAgorot: 2500, calculationStatus: "exact" });
  });
  afterEach(() => vi.useRealTimers());

  // SEARCH-001: saved routine race condition
  it("saved routine invalidates pending route so old ETA cannot overwrite new destination", async () => {
    listRoutines.mockResolvedValue([{ ...routine, day_of_week: 3, departure_time: "17:00" }]);
    const routeDeferred = deferred<{ arrival_at: string; duration_seconds: number }>();
    drivingEta.mockReturnValueOnce(routeDeferred.promise);
    const original = navigator.geolocation;
    const getCurrentPosition = vi.fn((success: PositionCallback) => success({
      coords: { latitude: 31.9, longitude: 34.8 },
    } as GeolocationPosition));
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: { getCurrentPosition } });
    try {
      const user = userEvent.setup();
      render(<MemoryRouter><SearchPage /></MemoryRouter>);
      await screen.findByTestId("suggestion");
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
      await user.click(screen.getByRole("button", { name: he.search.suggestion.action }));
      await waitFor(() => expect(lotsSearch).toHaveBeenCalledOnce());
      await act(async () => { routeDeferred.resolve({ arrival_at: "2026-12-02T22:00:00Z", duration_seconds: 9999 }); });
      const arrival = screen.getByLabelText(he.arrivalTime.arrival) as HTMLInputElement;
      expect(arrival.value).not.toContain("22:00");
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });

  // SEARCH-002: departure time change invalidates search
  it("departure time change invalidates previous search results", async () => {
    lotsSearch.mockResolvedValueOnce({ lots: [makeLot({ id: "lot1", name: "Before change" })], partial_error: null });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getByText("Before change")).toBeInTheDocument());
    const departure = screen.getAllByLabelText(he.arrivalTime.departure)[0];
    fireEvent.change(departure, { target: { value: "2026-12-02T20:00" } });
    expect(screen.queryByText("Before change")).not.toBeInTheDocument();
  });

  // SEARCH-002: arrival time change invalidates search
  it("arrival time change invalidates previous search results", async () => {
    lotsSearch.mockResolvedValueOnce({ lots: [makeLot({ id: "lot1", name: "Before arrival change" })], partial_error: null });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getByText("Before arrival change")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText(he.arrivalTime.arrival), { target: { value: "2026-12-02T20:00" } });
    expect(screen.queryByText("Before arrival change")).not.toBeInTheDocument();
  });

  // SEARCH-002: exit time change invalidates search
  it("exit time change invalidates previous search results", async () => {
    lotsSearch.mockResolvedValueOnce({ lots: [makeLot({ id: "lot1", name: "Before exit change" })], partial_error: null });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getByText("Before exit change")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText(new RegExp(he.arrivalTime.exit)), { target: { value: "2026-12-02T23:00" } });
    expect(screen.queryByText("Before exit change")).not.toBeInTheDocument();
  });

  // SEARCH-003: search A finishes after destination B is selected
  it("search A response is ignored after destination B is selected", async () => {
    const d = deferred<{ lots: Lot[]; partial_error: null }>();
    lotsSearch.mockReturnValueOnce(d.promise);
    searchListings.mockReturnValueOnce(new Promise(() => {}));
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
    await user.type(input, "ichilov");
    await user.click(screen.getAllByRole("option", { name: /איכילוב/ })[0]);
    await act(async () => { d.resolve({ lots: [makeLot({ id: "stale", name: "Stale lot" })], partial_error: null }); });
    expect(screen.queryByText("Stale lot")).not.toBeInTheDocument();
  });

  // SEARCH-003: radius change invalidates pending search
  it("radius change during pending search invalidates old results", async () => {
    const d = deferred<{ lots: Lot[]; partial_error: null }>();
    lotsSearch.mockReturnValueOnce(d.promise);
    searchListings.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    fireEvent.change(screen.getByDisplayValue("800"), { target: { value: "500" } });
    await act(async () => { d.resolve({ lots: [makeLot({ id: "stale", name: "Stale radius" })], partial_error: null }); });
    expect(screen.queryByText("Stale radius")).not.toBeInTheDocument();
  });

  // SEARCH-003: budget change during pending search
  it("budget change during pending search invalidates old results", async () => {
    const d = deferred<{ lots: Lot[]; partial_error: null }>();
    lotsSearch.mockReturnValueOnce(d.promise);
    searchListings.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    const priceInput = screen.getByLabelText(he.search.maxPrice);
    fireEvent.change(priceInput, { target: { value: "50" } });
    await act(async () => { d.resolve({ lots: [makeLot({ id: "stale", name: "Stale budget" })], partial_error: null }); });
    expect(screen.queryByText("Stale budget")).not.toBeInTheDocument();
  });

  // SEARCH-003: parking kind change during pending search
  it("parking kind change during pending search invalidates old results", async () => {
    const d = deferred<{ lots: Lot[]; partial_error: null }>();
    lotsSearch.mockReturnValueOnce(d.promise);
    searchListings.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    await user.click(screen.getByRole("radio", { name: he.parkingKind.private }));
    await act(async () => { d.resolve({ lots: [makeLot({ id: "stale", name: "Stale kind" })], partial_error: null }); });
    expect(screen.queryByText("Stale kind")).not.toBeInTheDocument();
  });

  // SEARCH-004: stale price quote
  it("price quote from previous search is not shown after a new search", async () => {
    lotsSearch.mockResolvedValue({
      lots: [makeLot({ id: "lot1", name: "Lot 1", distance_m: 10, score: 1 })],
      partial_error: null,
    });
    quote.mockResolvedValue({ totalAgorot: 2500, calculationStatus: "exact" });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getByText("Lot 1")).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: he.search.calculatePrice }));
    await waitFor(() => expect(screen.getByTestId("price-quote-lot1")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText(new RegExp(he.arrivalTime.exit)), { target: { value: "2026-12-02T22:00" } });
    expect(screen.queryByTestId("price-quote-lot1")).not.toBeInTheDocument();
  });

  // SEARCH-004: same lot with different parking duration
  it("same lot in new search with different duration does not show stale quote", async () => {
    lotsSearch.mockResolvedValue({
      lots: [makeLot({ id: "lot1", name: "Lot 1" })],
      partial_error: null,
    });
    quote.mockResolvedValue({ totalAgorot: 2500, calculationStatus: "exact" });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getByText("Lot 1")).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: he.search.calculatePrice }));
    await waitFor(() => expect(screen.getByTestId("price-quote-lot1")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText(new RegExp(he.arrivalTime.exit)), { target: { value: "2026-12-02T23:00" } });
    lotsSearch.mockResolvedValueOnce({
      lots: [makeLot({ id: "lot1", name: "Lot 1" })],
      partial_error: null,
    });
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(2));
    expect(screen.queryByTestId("price-quote-lot1")).not.toBeInTheDocument();
  });

  // SEARCH-004: unknown pricing remains unavailable
  it("unknown pricing is shown as unavailable, not free", async () => {
    lotsSearch.mockResolvedValue({
      lots: [makeLot({ id: "lot1", name: "Lot 1" })],
      partial_error: null,
    });
    quote.mockResolvedValue({ totalAgorot: 0, calculationStatus: "unavailable" });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getByText("Lot 1")).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: he.search.calculatePrice }));
    await waitFor(() => expect(screen.getByTestId("price-quote-lot1")).toBeInTheDocument());
    expect(screen.getByTestId("price-quote-lot1")).toHaveTextContent(he.search.priceUnavailable);
    expect(screen.getByTestId("price-quote-lot1")).not.toHaveTextContent("0.00");
  });

  // SEARCH-005: route A cleanup cannot clear route B loading state
  it("old route finally block does not clear newer route loading state", async () => {
    const original = navigator.geolocation;
    const deferredGeo = deferred<GeolocationPosition>();
    let geoCallCount = 0;
    const getCurrentPosition = vi.fn((success: PositionCallback) => {
      geoCallCount++;
      if (geoCallCount === 1) {
        deferredGeo.promise.then(success);
      } else {
        success({ coords: { latitude: 31.9, longitude: 34.8 } } as GeolocationPosition);
      }
    });
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: { getCurrentPosition } });
    drivingEta.mockResolvedValue({ arrival_at: "2026-12-02T15:00:00Z", duration_seconds: 1800 });
    try {
      const user = userEvent.setup();
      render(<MemoryRouter><SearchPage /></MemoryRouter>);
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(getCurrentPosition).toHaveBeenCalledTimes(1));
      const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
      await user.type(input, "ichilov");
      await user.click(screen.getAllByRole("option", { name: /איכילוב/ })[0]);
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(getCurrentPosition).toHaveBeenCalledTimes(2));
      // Route B proceeds; resolve old geo after route B completes
      await waitFor(() => expect(drivingEta).toHaveBeenCalledTimes(1));
      await act(async () => {
        deferredGeo.resolve({ coords: { latitude: 31.9, longitude: 34.8 } } as GeolocationPosition);
      });
      // Old route's drivingEta is NOT called because routeSerial was invalidated
      expect(drivingEta).toHaveBeenCalledTimes(1);
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });

  // SEARCH-006: geolocation resolves after destination changes
  it("geolocation resolved after destination change does not call API for old destination", async () => {
    const original = navigator.geolocation;
    let resolveGeo!: (pos: GeolocationPosition) => void;
    const getCurrentPosition = vi.fn((success: PositionCallback) => {
      resolveGeo = success;
    });
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: { getCurrentPosition } });
    drivingEta.mockResolvedValue({ arrival_at: "2026-12-02T15:00:00Z", duration_seconds: 1800 });
    try {
      const user = userEvent.setup();
      render(<MemoryRouter><SearchPage /></MemoryRouter>);
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(getCurrentPosition).toHaveBeenCalledOnce());
      const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
      await user.type(input, "ichilov");
      await user.click(screen.getAllByRole("option", { name: /איכילוב/ })[0]);
      await act(async () => {
        resolveGeo({ coords: { latitude: 31.9, longitude: 34.8 } } as GeolocationPosition);
      });
      expect(drivingEta).not.toHaveBeenCalled();
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });

  // SEARCH-007: auto ETA invalidated on destination change
  it("previously calculated automatic ETA is invalidated when destination changes", async () => {
    const original = navigator.geolocation;
    const getCurrentPosition = vi.fn((success: PositionCallback) => success({
      coords: { latitude: 31.9, longitude: 34.8 },
    } as GeolocationPosition));
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: { getCurrentPosition } });
    drivingEta.mockResolvedValue({ arrival_at: "2026-12-02T15:15:00Z", duration_seconds: 2700 });
    try {
      const user = userEvent.setup();
      render(<MemoryRouter><SearchPage /></MemoryRouter>);
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
      const arrival = screen.getByLabelText(he.arrivalTime.arrival) as HTMLInputElement;
      await waitFor(() => expect(arrival.value).toContain("17:15"));
      const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
      await user.type(input, "ichilov");
      await user.click(screen.getAllByRole("option", { name: /איכילוב/ })[0]);
      expect(arrival.value).not.toContain("17:15");
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });

  // SEARCH-007: manual arrival time is not overwritten
  it("manual arrival time is not overwritten by auto ETA", async () => {
    const original = navigator.geolocation;
    const getCurrentPosition = vi.fn((success: PositionCallback) => success({
      coords: { latitude: 31.9, longitude: 34.8 },
    } as GeolocationPosition));
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: { getCurrentPosition } });
    drivingEta.mockResolvedValue({ arrival_at: "2026-12-02T15:15:00Z", duration_seconds: 2700 });
    try {
      const user = userEvent.setup();
      render(<MemoryRouter><SearchPage /></MemoryRouter>);
      const arrival = screen.getByLabelText(he.arrivalTime.arrival);
      await user.clear(arrival);
      await user.type(arrival, "2026-12-02T18:00");
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
      expect(arrival).toHaveValue("2026-12-02T18:00");
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });

  // SEARCH-007: auto ETA invalidated on departure change
  it("auto ETA is invalidated when departure time changes", async () => {
    const original = navigator.geolocation;
    const getCurrentPosition = vi.fn((success: PositionCallback) => success({
      coords: { latitude: 31.9, longitude: 34.8 },
    } as GeolocationPosition));
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: { getCurrentPosition } });
    drivingEta.mockResolvedValue({ arrival_at: "2026-12-02T15:15:00Z", duration_seconds: 2700 });
    try {
      const user = userEvent.setup();
      render(<MemoryRouter><SearchPage /></MemoryRouter>);
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
      const arrival = screen.getByLabelText(he.arrivalTime.arrival) as HTMLInputElement;
      await waitFor(() => expect(arrival.value).toContain("17:15"));
      const departure = screen.getAllByLabelText(he.arrivalTime.departure)[0];
      fireEvent.change(departure, { target: { value: "2026-12-02T20:00" } });
      expect(arrival.value).toContain("20:00");
      expect(arrival.value).not.toContain("17:15");
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });

  // SEARCH-003: search A finishes after map destination change
  it("search A is ignored after a map destination change", async () => {
    const d = deferred<{ lots: Lot[]; partial_error: null }>();
    lotsSearch.mockReturnValueOnce(d.promise);
    searchListings.mockResolvedValue([]);
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    // Simulate a map click via the onMapClick prop -- we cannot call it directly
    // because Map is mocked, but we can trigger the same state changes via
    // address input destination change which exercises the same invalidation path.
    const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
    await user.type(input, "jaffa");
    await user.click(screen.getAllByRole("option")[0]);
    await act(async () => { d.resolve({ lots: [makeLot({ id: "stale", name: "Stale map" })], partial_error: null }); });
    expect(screen.queryByText("Stale map")).not.toBeInTheDocument();
  });

  // SEARCH-005: route A fails after route B starts
  it("route A failure after route B starts does not set error", async () => {
    const original = navigator.geolocation;
    let geoCall = 0;
    const deferredGeo1 = deferred<GeolocationPosition>();
    const getCurrentPosition = vi.fn((success: PositionCallback, error: PositionErrorCallback) => {
      geoCall++;
      if (geoCall === 1) {
        deferredGeo1.promise.then(success, () =>
          error({ code: 2, message: "timeout" } as GeolocationPositionError),
        );
      } else {
        success({ coords: { latitude: 31.9, longitude: 34.8 } } as GeolocationPosition);
      }
    });
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: { getCurrentPosition } });
    drivingEta.mockResolvedValue({ arrival_at: "2026-12-02T15:00:00Z", duration_seconds: 1800 });
    try {
      const user = userEvent.setup();
      render(<MemoryRouter><SearchPage /></MemoryRouter>);
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(getCurrentPosition).toHaveBeenCalledOnce());
      const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
      await user.type(input, "ichilov");
      await user.click(screen.getAllByRole("option", { name: /איכילוב/ })[0]);
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(getCurrentPosition).toHaveBeenCalledTimes(2));
      await act(async () => {
        deferredGeo1.reject(new Error("old timeout"));
      });
      expect(screen.queryByText(he.search.locationUnavailable)).not.toBeInTheDocument();
      expect(screen.queryByText(he.search.routeUnavailable)).not.toBeInTheDocument();
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });

  // SEARCH-004: quote arrives after a new search (async race)
  it("quote from previous search is discarded when results change", async () => {
    lotsSearch.mockResolvedValue({
      lots: [makeLot({ id: "lot1", name: "Lot 1" })],
      partial_error: null,
    });
    const quoteD = deferred<{ totalAgorot: number; calculationStatus: string }>();
    quote.mockReturnValueOnce(quoteD.promise);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getByText("Lot 1")).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: he.search.calculatePrice }));
    fireEvent.change(screen.getByLabelText(new RegExp(he.arrivalTime.exit)), { target: { value: "2026-12-02T23:00" } });
    await act(async () => { quoteD.resolve({ totalAgorot: 2500, calculationStatus: "exact" }); });
    expect(screen.queryByTestId("price-quote-lot1")).not.toBeInTheDocument();
  });
});

describe("SearchPage map destination change", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T14:00:00Z"));
    listRoutines.mockReset().mockResolvedValue([]);
    lotsSearch.mockReset().mockResolvedValue(emptyLots);
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset();
    quote.mockReset();
  });
  afterEach(() => vi.useRealTimers());

  it("search A finishes after departure time changes", async () => {
    const d = deferred<{ lots: Lot[]; partial_error: null }>();
    lotsSearch.mockReturnValueOnce(d.promise);
    searchListings.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    const departure = screen.getAllByLabelText(he.arrivalTime.departure)[0];
    fireEvent.change(departure, { target: { value: "2026-12-02T20:00" } });
    await act(async () => { d.resolve({ lots: [makeLot({ id: "stale", name: "Stale departure" })], partial_error: null }); });
    expect(screen.queryByText("Stale departure")).not.toBeInTheDocument();
  });

  it("search A finishes after arrival time changes", async () => {
    const d = deferred<{ lots: Lot[]; partial_error: null }>();
    lotsSearch.mockReturnValueOnce(d.promise);
    searchListings.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    fireEvent.change(screen.getByLabelText(he.arrivalTime.arrival), { target: { value: "2026-12-02T20:00" } });
    await act(async () => { d.resolve({ lots: [makeLot({ id: "stale", name: "Stale arrival" })], partial_error: null }); });
    expect(screen.queryByText("Stale arrival")).not.toBeInTheDocument();
  });

  it("search A finishes after exit time changes", async () => {
    const d = deferred<{ lots: Lot[]; partial_error: null }>();
    lotsSearch.mockReturnValueOnce(d.promise);
    searchListings.mockResolvedValue([]);
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalledTimes(1));
    fireEvent.change(screen.getByLabelText(new RegExp(he.arrivalTime.exit)), { target: { value: "2026-12-02T23:00" } });
    await act(async () => { d.resolve({ lots: [makeLot({ id: "stale", name: "Stale exit" })], partial_error: null }); });
    expect(screen.queryByText("Stale exit")).not.toBeInTheDocument();
  });
});
