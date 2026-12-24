import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthProvider";
import { he } from "../i18n/he";
import { voiceHe } from "../lib/voice";
import type { RecommendedLot } from "../api/services";
import type { Routine } from "../types";
import { SearchPage } from "./SearchPage";

const listRoutines = vi.fn();
const searchV2Spy = vi.fn();
const searchListings = vi.fn();
const listSavedLocations = vi.fn();
const drivingEta = vi.fn();
const transcribeSpy = vi.fn();
const interpretSpy = vi.fn();
const resolveSpy = vi.fn();

vi.mock("../api/services", () => ({
  routinesApi: {
    list: () => listRoutines(),
    create: vi.fn(),
    remove: vi.fn(),
  },
  savedLocationsApi: { list: () => listSavedLocations(), create: vi.fn(), remove: vi.fn() },
  lotsApi: {
    searchV2: (p: unknown) => searchV2Spy(p),
    drivingEta: (o: unknown, d: unknown, at?: string, signal?: AbortSignal) => drivingEta(o, d, at, signal),
  },
  marketplaceApi: { searchListings: (p: unknown) => searchListings(p) },
  voiceApi: { transcribe: (...a: unknown[]) => transcribeSpy(...a), interpret: (...a: unknown[]) => interpretSpy(...a), resolve: (...a: unknown[]) => resolveSpy(...a) },
}));
vi.mock("../components/VoiceSearchButton", () => ({
  VoiceSearchButton: ({ onRecordingComplete, onRecordingStart, disabled }: { onRecordingComplete: (b: Blob) => void; onRecordingStart?: () => void; disabled?: boolean }) => (
    <button type="button" disabled={disabled} onClick={() => { onRecordingStart?.(); onRecordingComplete(new Blob(["a"], { type: "audio/webm" })); }}>fake-mic</button>
  ),
}));
vi.mock("../components/Map", () => ({
  Map: () => <div data-testid="map" />,
  MARKER_COLORS: { AVAILABLE: "", LIMITED: "", FULL: "", UNKNOWN: "", PRIVATE: "" },
}));

function Wrapper({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider>
      <MemoryRouter>{children}</MemoryRouter>
    </AuthProvider>
  );
}

function renderSearchPage() {
  return render(<SearchPage />, { wrapper: Wrapper });
}

const routine: Routine = {
  id: "r1",
  user_id: "u1",
  label: "\u05e2\u05d1\u05d5\u05d3\u05d4",
  destination_lat: 32.0853,
  destination_lon: 34.7818,
  day_of_week: 0, // Sunday
  departure_time: "08:30",
  city: "tel_aviv",
  enabled: true,
  origin_lat: null,
  origin_lon: null,
  days_of_week: null,
  duration_minutes: null,
  max_budget_agorot: null,
  radius_m: null,
  parking_kind: null,
};

/** Build a minimal RecommendedLot for use in mock returns. */
function makeRecommendedLot(id: string, overrides: Partial<RecommendedLot> = {}): RecommendedLot {
  return {
    lot_id: id,
    name: `Lot ${id}`,
    lat: 32.07,
    lon: 34.77,
    address: null,
    parking_arrival_at: null,
    destination_arrival_at: null,
    driving: { duration_seconds: null, status: "unavailable", provider: null },
    walking: { duration_seconds: null, status: "unavailable", provider: null },
    price: {
      total_agorot: null,
      status: "unavailable",
      billed_hours: null,
      capped_by_daily_maximum: false,
      unavailable_reason: "not verified",
      tariff_source: null,
      tariff_source_url: null,
      tariff_verified_at: null,
      tariff_confidence: "unknown",
      tariff_observed_at: null,
      applied_tariff_rules: [],
      limitations: ["not verified"],
    },
    availability: {
      tier: "AVAILABLE",
      source: "live",
      is_stale: false,
      freshness_minutes: 5,
      confidence: 1,
    },
    distance_m: 500,
    ranking: {
      score: 0.8,
      availability_score: 0.9,
      price_score: 0.5,
      drive_score: 0.5,
      walk_score: 0.5,
      distance_score: 0.9,
      reasons: [],
      missing: [],
      limitations: [],
    },
    ...overrides,
  };
}

function makeV2Response(recommendations: RecommendedLot[] = []) {
  return {
    recommendations,
    total_candidates: recommendations.length,
    shortlisted: recommendations.length,
    routing_active: false,
    generated_at: new Date().toISOString(),
    constraint_messages: [],
    degradation_messages: [],
  };
}

describe("SearchPage frozen surfaces", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-29T06:00:00Z")); // Sunday 08:00 Jerusalem
    listRoutines.mockReset().mockResolvedValue([routine]);
    listSavedLocations.mockReset().mockResolvedValue([]);
    searchV2Spy.mockReset().mockResolvedValue(makeV2Response());
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset().mockResolvedValue({ arrival_at: "2026-11-29T07:15:00Z", duration_seconds: 4500 });
  });
  afterEach(() => vi.useRealTimers());

  it.skip("shows today's upcoming routine and runs the search with its destination and time", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    const card = await screen.findByTestId("suggestion");
    expect(card).toHaveTextContent("\u05d9\u05d5\u05e6\u05d0 \u05d4\u05d9\u05d5\u05dd \u05d1-08:30 \u05dc\u05e2\u05d1\u05d5\u05d3\u05d4");
    await user.click(screen.getByRole("button", { name: he.search.suggestion.action }));
    // applySuggestion populates form; user must click Submit
    await waitFor(() => expect(screen.getByRole("button", { name: he.search.submit })).not.toBeDisabled());
    fireEvent.change(screen.getByLabelText(he.arrivalTime.arrival), { target: { value: "08:45" } });
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledTimes(1));
    expect(searchV2Spy.mock.calls[0][0]).toMatchObject({
      destination: { lat: 32.0853, lon: 34.7818 },
      departure_at: "2026-11-29T06:30:00.000Z",
    });
    expect(searchListings.mock.calls[0][0]).toMatchObject({ start_at: "2026-11-29T06:45:00.000Z" });
  });

  it("does not poll or render routine suggestions", async () => {
    renderSearchPage();
    await screen.findByRole("button", { name: he.search.submit });
    expect(listRoutines).not.toHaveBeenCalled();
    expect(screen.queryByTestId("suggestion")).not.toBeInTheDocument();
  });

  it.skip("shows no card when the routine is on another day", async () => {
    listRoutines.mockResolvedValue([{ ...routine, day_of_week: 2 }]);
    renderSearchPage();
    await waitFor(() => expect(listRoutines).toHaveBeenCalled());
    expect(screen.queryByTestId("suggestion")).not.toBeInTheDocument();
  });

  it.skip("shows no card when the routine is disabled", async () => {
    listRoutines.mockResolvedValue([{ ...routine, enabled: false }]);
    renderSearchPage();
    await waitFor(() => expect(listRoutines).toHaveBeenCalled());
    expect(screen.queryByTestId("suggestion")).not.toBeInTheDocument();
  });

  it.skip("matches routine when days_of_week includes today", async () => {
    listRoutines.mockResolvedValue([{ ...routine, day_of_week: 2, days_of_week: [0, 2, 4] }]);
    renderSearchPage();
    expect(await screen.findByTestId("suggestion")).toBeInTheDocument();
  });

  it.skip("dismisses suggestion on dismiss click", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await screen.findByTestId("suggestion");
    await user.click(screen.getByRole("button", { name: he.search.suggestion.dismiss }));
    expect(screen.queryByTestId("suggestion")).not.toBeInTheDocument();
  });

  it.skip("adjusts exitAt when suggestion arrival would fall after the current exit time", async () => {
    listRoutines.mockResolvedValue([{ ...routine, departure_time: "09:30" }]);
    const user = userEvent.setup();
    renderSearchPage();
    await screen.findByTestId("suggestion");
    await user.click(screen.getByRole("button", { name: he.search.suggestion.action }));
    // applySuggestion populates form; user must click Submit
    await waitFor(() => expect(screen.getByRole("button", { name: he.search.submit })).not.toBeDisabled());
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    const { departure_at: arrival, duration_minutes: duration } = searchV2Spy.mock.calls[0][0] as {
      departure_at: string;
      duration_minutes: number;
    };
    expect(arrival).toBe("2026-11-29T07:30:00.000Z"); // 09:30 Jerusalem = 07:30 UTC
    expect(duration).toBeGreaterThanOrEqual(60);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it.skip("does not fire a concurrent search when busy", async () => {
    let resolveV2!: (v: unknown) => void;
    searchV2Spy.mockReturnValue(new Promise((r) => { resolveV2 = r; }));
    const user = userEvent.setup();
    renderSearchPage();
    await screen.findByTestId("suggestion");
    // Apply suggestion — sets destination, enables submit
    await user.click(screen.getByRole("button", { name: he.search.suggestion.action }));
    const submitBtn = screen.getByRole("button", { name: he.search.submit });
    await waitFor(() => expect(submitBtn).not.toBeDisabled());
    // First submit — starts search, button becomes disabled
    await user.click(submitBtn);
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    // Submit again while busy → button is disabled, no second call
    expect(submitBtn).toBeDisabled();
    resolveV2(makeV2Response());
    expect(searchV2Spy).toHaveBeenCalledOnce();
  });

  it("coalesces duplicate synchronous submits for the same search", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    const destination = screen.getByPlaceholderText(he.search.addressPlaceholder);
    await user.click(destination);
    const suggestions = await screen.findAllByRole("option");
    await user.click(suggestions[0]);

    const form = screen.getByRole("button", { name: he.search.submit }).closest("form");
    expect(form).not.toBeNull();
    fireEvent.submit(form!);
    fireEvent.submit(form!);

    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledTimes(1));
  });
});

describe("SearchPage redesigned form", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T14:00:00Z"));
    listRoutines.mockReset().mockResolvedValue([]);
    listSavedLocations.mockReset().mockResolvedValue([]);
    searchV2Spy.mockReset().mockResolvedValue(makeV2Response());
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset();
  });
  afterEach(() => vi.useRealTimers());

  /** Helper: select a destination from the address input suggestion list */
  async function pickDestination(user: ReturnType<typeof userEvent.setup>) {
    const destInput = screen.getByPlaceholderText(he.search.addressPlaceholder);
    await user.click(destInput);
    const suggestion = await screen.findAllByRole("option");
    await user.click(suggestion[0]);
  }

  /** Private parking is only searched for a confirmed arrival. */
  function enterArrival() {
    fireEvent.change(screen.getByLabelText(he.arrivalTime.arrival), { target: { value: "16:45" } });
  }

  it("does not expose a public price filter", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await pickDestination(user);
    expect(screen.queryByLabelText(he.search.maxPrice)).not.toBeInTheDocument();
  });


  it("passes vehicle_type=car to the marketplace API", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await pickDestination(user);
    enterArrival();
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(searchListings).toHaveBeenCalled());
    expect(searchListings.mock.calls[0][0].vehicle_type).toBe("car");
  });

  it("requires destination before searching", async () => {
    renderSearchPage();
    expect(screen.getByRole("button", { name: he.search.submit })).toBeDisabled();
  });

  it("enables the search as soon as a typed destination is applied by default", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    const input = screen.getByPlaceholderText(he.search.addressPlaceholder);
    await user.type(input, "חניה ליד כיכר דיזנגוף");
    const submit = screen.getByRole("button", { name: he.search.submit });
    await waitFor(() => expect(submit).toBeEnabled());
    expect(input).toHaveValue("כיכר דיזנגוף");
    await user.click(submit);
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    expect(searchV2Spy.mock.calls[0][0]).toMatchObject({ destination: { lat: 32.0777, lon: 34.7745 } });
  });

  it("does not expose duration or fixed-exit controls in search", () => {
    renderSearchPage();
    expect(screen.queryByRole("radio", { name: he.search.useFixedExit })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(he.search.parkingDuration)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(he.search.maxWalkingDistance)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(he.search.maxPrice)).not.toBeInTheDocument();
  });

  it("keeps unrestricted internal search defaults while hiding their controls", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await pickDestination(user);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    const request = searchV2Spy.mock.calls[0][0];
    expect(request.duration_minutes).toBe(120);
    expect(request.max_walking_distance_m).toBeNull();
    expect(request.max_total_agorot).toBeNull();
    expect(request.parking_kind).toBe("public");
    expect(request.exit_at).toBeUndefined();
  });

  it("shows recommended lot cards for V2 public lot results", async () => {
    const recs = Array.from({ length: 3 }, (_, i) => makeRecommendedLot(`lot${i}`));
    searchV2Spy.mockResolvedValue(makeV2Response(recs));
    const user = userEvent.setup();
    renderSearchPage();
    await pickDestination(user);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getAllByTestId("recommended-lot-card")).toHaveLength(3));
    expect(screen.getByLabelText(he.search.sortBy)).toBeInTheDocument();
  });

  it("sorts availability evidence before unknown status", async () => {
    const available = makeRecommendedLot("available", { availability: { tier: "AVAILABLE", source: "live", is_stale: false, freshness_minutes: 2, confidence: 1 } });
    const unknown = makeRecommendedLot("unknown", { availability: { tier: "UNKNOWN", source: "none", is_stale: false, freshness_minutes: null, confidence: 0 } });
    searchV2Spy.mockResolvedValue(makeV2Response([unknown, available]));
    const user = userEvent.setup();
    renderSearchPage();
    await pickDestination(user);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getAllByTestId("recommended-lot-card")).toHaveLength(2));
    await user.selectOptions(screen.getByLabelText(he.search.sortBy), "availability");
    const cards = screen.getAllByTestId("recommended-lot-card");
    expect(within(cards[0]).getByRole("heading")).toHaveTextContent("Lot available");
    expect(within(cards[1]).getByRole("heading")).toHaveTextContent("Lot unknown");
  });

  it("does not treat stale or over-age occupancy as fresh availability for sorting", async () => {
    const stale = makeRecommendedLot("stale", { availability: { tier: "AVAILABLE", source: "live", is_stale: true, freshness_minutes: 2, confidence: 1 } });
    const fresh = makeRecommendedLot("fresh", { availability: { tier: "AVAILABLE", source: "live", is_stale: false, freshness_minutes: 2, confidence: 1 } });
    searchV2Spy.mockResolvedValue(makeV2Response([stale, fresh]));
    const user = userEvent.setup();
    renderSearchPage();
    await pickDestination(user);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getAllByTestId("recommended-lot-card")).toHaveLength(2));
    await user.selectOptions(screen.getByLabelText(he.search.sortBy), "availability");
    expect(within(screen.getAllByTestId("recommended-lot-card")[0]).getByRole("heading")).toHaveTextContent("Lot fresh");
  });

  it("resets result presentation when a new search starts", async () => {
    searchV2Spy.mockResolvedValue(makeV2Response([
      makeRecommendedLot("first"),
      makeRecommendedLot("second"),
    ]));
    const user = userEvent.setup();
    renderSearchPage();
    await pickDestination(user);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getAllByTestId("recommended-lot-card")).toHaveLength(2));
    await user.selectOptions(screen.getByLabelText(he.search.sortBy), "driving");

    searchV2Spy.mockResolvedValue(makeV2Response([
      makeRecommendedLot("new-first"),
      makeRecommendedLot("new-second"),
    ]));
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getAllByTestId("recommended-lot-card")).toHaveLength(2));
    expect(screen.getByLabelText(he.search.sortBy)).toHaveValue("recommended");
  });

  it("searches the default all-inventory mode without exposing parking type", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await pickDestination(user);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    expect(screen.queryByRole("radio", { name: he.parkingKind.public })).not.toBeInTheDocument();
  });

  it("keeps private availability validation behind the default all-inventory mode", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await pickDestination(user);
    enterArrival();
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
    expect(searchV2Spy).toHaveBeenCalledOnce();
    expect(screen.queryByRole("radio", { name: he.parkingKind.private })).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("restore automatic arrival resets to departure rather than keeping the manual time", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    const arrival = screen.getByLabelText(he.arrivalTime.arrival) as HTMLInputElement;
    const departure = screen.getAllByLabelText(he.arrivalTime.departure)[0] as HTMLInputElement;
    const automaticValue = departure.value;
    fireEvent.change(arrival, { target: { value: "18:00" } });
    expect(arrival.value).toBe("18:00");
    await user.click(screen.getByRole("button", { name: he.arrivalTime.restoreAuto }));
    expect(arrival.value).toBe(automaticValue);
  });

  it("disables submit when destination is typed but not confirmed from suggestions", async () => {
    renderSearchPage();
    fireEvent.change(screen.getByPlaceholderText(he.search.addressPlaceholder), { target: { value: "unknown destination" } });
    expect(screen.getByRole("button", { name: he.search.submit })).toBeDisabled();
    expect(searchV2Spy).not.toHaveBeenCalled();
    expect(searchListings).not.toHaveBeenCalled();
  });

  it.each(["public", "private"] as const)("reports total failure when the default search sources fail (%s)", async () => {
    const user = userEvent.setup();
    searchV2Spy.mockRejectedValue(new Error("offline"));
    searchListings.mockRejectedValue(new Error("offline"));
    renderSearchPage();
    await pickDestination(user);
    enterArrival();
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    expect(await screen.findByRole("alert")).toHaveTextContent(he.search.bothFailed);
  });

  it("rejects an empty arrival time before calling either API", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await pickDestination(user);
    fireEvent.change(screen.getByLabelText(he.arrivalTime.arrival), { target: { value: "" } });
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    expect(await screen.findByRole("alert")).toHaveTextContent(he.search.invalidRange);
    expect(searchV2Spy).not.toHaveBeenCalled();
    expect(searchListings).not.toHaveBeenCalled();
  });

  it("fills arrival from a traffic route and allows a manual override", async () => {
    listRoutines.mockResolvedValue([]);
    drivingEta.mockResolvedValue({ arrival_at: "2026-12-02T14:45:00Z", duration_seconds: 2700 });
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
      renderSearchPage();
      await pickDestination(user);
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(drivingEta).toHaveBeenCalled());
      expect(getCurrentPosition).toHaveBeenCalledWith(expect.any(Function), expect.any(Function), expect.objectContaining({ maximumAge: 60000 }));
      expect(drivingEta.mock.calls[0][2]).toBeUndefined();
      const arrival = screen.getByLabelText(he.arrivalTime.arrival);
      await waitFor(() => expect(arrival).toHaveValue("16:45"));
      await user.clear(arrival);
      await user.type(arrival, "18:00");
      expect(arrival).toHaveValue("18:00");
      await user.click(screen.getByRole("button", { name: he.search.calculateArrival }));
      await waitFor(() => expect(drivingEta).toHaveBeenCalledTimes(2));
      // After first GPS call, origin coords are cached — second click reuses them.
      expect(getCurrentPosition).toHaveBeenCalledTimes(1);
      expect(arrival).toHaveValue("18:00");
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
      renderSearchPage();
      await userEvent.setup().click(screen.getByRole("button", { name: he.search.calculateArrival }));
      expect(await screen.findByRole("status")).toHaveTextContent(he.origin.permissionDenied);
      expect(getCurrentPosition).toHaveBeenCalledTimes(1);
      expect(drivingEta).not.toHaveBeenCalled();
    } finally {
      Object.defineProperty(navigator, "geolocation", { configurable: true, value: original });
    }
  });
});

describe("SearchPage arrival confirmation and constraints", () => {
  const originalGeolocation = navigator.geolocation;

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T14:00:00Z"));
    listRoutines.mockReset().mockResolvedValue([]);
    listSavedLocations.mockReset().mockResolvedValue([]);
    searchV2Spy.mockReset().mockResolvedValue(makeV2Response());
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset().mockResolvedValue({ arrival_at: "2026-12-02T14:45:00Z", duration_seconds: 2700 });
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: {
        getCurrentPosition: (success: PositionCallback) =>
          success({ coords: { latitude: 31.9, longitude: 34.8 } } as GeolocationPosition),
      },
    });
  });
  afterEach(() => {
    vi.useRealTimers();
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: originalGeolocation });
  });

  async function ready() {
    const user = userEvent.setup();
    renderSearchPage();
    await user.click(screen.getByPlaceholderText(he.search.addressPlaceholder));
    await user.click((await screen.findAllByRole("option"))[0]);
    const arrival = screen.getByLabelText(he.arrivalTime.arrival) as HTMLInputElement;
    const departure = screen.getAllByLabelText(he.arrivalTime.departure)[0] as HTMLInputElement;
    return { user, arrival, departure };
  }
  const click = (user: ReturnType<typeof userEvent.setup>, name: string) =>
    user.click(screen.getByRole("button", { name }));

  it("does not search private parking until the arrival time is confirmed", async () => {
    const { user, departure } = await ready();
    await click(user, he.search.submit);
    expect(await screen.findByText(he.search.arrivalUnconfirmed)).toBeInTheDocument();
    expect(searchV2Spy).toHaveBeenCalledOnce();
    expect(searchV2Spy.mock.calls[0][0].arrival_at).toBeUndefined();
    expect(searchListings).not.toHaveBeenCalled();

    // The button itself runs the search; no second submit is needed.
    await click(user, he.search.useDepartureAsArrival);
    await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
    expect(await screen.findByRole("heading", { name: he.search.listingsHeading })).toBeInTheDocument();
    expect(screen.queryByText(he.search.arrivalUnconfirmed)).not.toBeInTheDocument();
    expect(searchV2Spy.mock.calls[1][0].arrival_at).toBe(searchListings.mock.calls[0][0].start_at);
    expect(searchListings.mock.calls[0][0].start_at).toBe(new Date("2026-12-02T14:00:00Z").toISOString());
    expect(departure.value).toBe("16:00");
  });

  it("adds the private parking with one tap on 'use my location'", async () => {
    const { user, arrival } = await ready();
    await click(user, he.search.submit);
    await user.click(await screen.findByRole("button", { name: he.search.useMyLocation }));
    expect(await screen.findByRole("heading", { name: he.search.listingsHeading })).toBeInTheDocument();
    await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
    expect(searchListings.mock.calls[0][0].start_at).toBe("2026-12-02T14:45:00.000Z");
    expect(drivingEta).toHaveBeenCalledOnce();
    expect(drivingEta.mock.calls[0][0]).toEqual({ lat: 31.9, lon: 34.8 });
    // The same search again, now with the driver's real origin.
    expect(searchV2Spy).toHaveBeenCalledTimes(2);
    expect(searchV2Spy.mock.calls[1][0]).toMatchObject({
      destination: searchV2Spy.mock.calls[0][0].destination,
      origin: { lat: 31.9, lon: 34.8, fromGps: true },
    });
    expect(arrival).toHaveValue("16:45");
    await waitFor(() => expect(screen.queryByText(he.search.arrivalUnconfirmed)).not.toBeInTheDocument());
  });

  it("does not lose the calculated arrival when the route is slower than the automatic refresh", async () => {
    let finish!: (v: unknown) => void;
    drivingEta.mockReturnValue(new Promise((r) => { finish = r; }));
    const { user } = await ready();
    await click(user, he.search.submit);
    await user.click(await screen.findByRole("button", { name: he.search.useMyLocation }));
    await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
    await act(() => new Promise((r) => setTimeout(r, 700)));
    await act(async () => finish({ arrival_at: "2026-12-02T14:45:00Z", duration_seconds: 2700 }));
    await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
    expect(drivingEta).toHaveBeenCalledOnce();
  });

  it("keeps the public results and the other button when location is denied", async () => {
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: { getCurrentPosition: (_ok: PositionCallback, fail: PositionErrorCallback) =>
        fail({ code: 1, message: "no" } as GeolocationPositionError) },
    });
    searchV2Spy.mockResolvedValue(makeV2Response([makeRecommendedLot("a")]));
    const { user } = await ready();
    await click(user, he.search.submit);
    await user.click(await screen.findByRole("button", { name: he.search.useMyLocation }));
    expect(await screen.findByText(he.origin.permissionDenied)).toBeInTheDocument();
    expect(screen.getByText("Lot a")).toBeInTheDocument();
    expect(drivingEta).not.toHaveBeenCalled();
    expect(searchListings).not.toHaveBeenCalled();
    await click(user, he.search.useDepartureAsArrival);
    await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
  });

  it("says the route failed and searches nothing with a made-up arrival", async () => {
    drivingEta.mockRejectedValue(new Error("down"));
    const { user } = await ready();
    await click(user, he.search.submit);
    await user.click(await screen.findByRole("button", { name: he.search.useMyLocation }));
    expect(await screen.findByRole("alert")).toHaveTextContent(he.search.arrivalFailed);
    await act(() => new Promise((r) => setTimeout(r, 700)));
    expect(drivingEta).toHaveBeenCalledOnce();
    expect(searchV2Spy).toHaveBeenCalledOnce();
    expect(searchListings).not.toHaveBeenCalled();
  });

  it("ignores a late position after the driver changed the destination", async () => {
    let locate!: PositionCallback;
    Object.defineProperty(navigator, "geolocation", {
      configurable: true, value: { getCurrentPosition: (ok: PositionCallback) => { locate = ok; } },
    });
    const { user } = await ready();
    await click(user, he.search.submit);
    await user.click(await screen.findByRole("button", { name: he.search.useMyLocation }));
    await user.type(screen.getByPlaceholderText(he.search.addressPlaceholder), "x");
    await act(async () => locate({ coords: { latitude: 31.9, longitude: 34.8 } } as GeolocationPosition));
    expect(drivingEta).not.toHaveBeenCalled();
    expect(searchV2Spy).toHaveBeenCalledOnce();
  });

  it("searches private parking with a calculated arrival", async () => {
    const { user, arrival } = await ready();
    await click(user, he.search.calculateArrival);
    await waitFor(() => expect(arrival).toHaveValue("16:45"));
    await click(user, he.search.submit);
    await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
    expect(searchListings.mock.calls[0][0].start_at).toBe("2026-12-02T14:45:00.000Z");
  });

  describe("when the search is pressed while the arrival is still being calculated", () => {
    const route = { arrival_at: "2026-12-02T14:45:00Z", duration_seconds: 2700 };
    beforeEach(() => searchV2Spy.mockResolvedValue(makeV2Response([makeRecommendedLot("a")])));

    it("searches with that arrival, public and private, and keeps the results", async () => {
      let finish!: (v: unknown) => void;
      drivingEta.mockReturnValue(new Promise((r) => { finish = r; }));
      const { user } = await ready();
      await click(user, he.search.calculateArrival);
      await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
      await click(user, he.search.submit);
      expect(screen.getAllByRole("button", { name: he.search.searching })[0]).toBeDisabled();
      await act(async () => finish(route));
      expect(await screen.findByText("Lot a")).toBeInTheDocument();
      await act(() => new Promise((r) => setTimeout(r, 700)));
      expect(screen.getByText("Lot a")).toBeInTheDocument();
      expect(searchV2Spy).toHaveBeenCalledOnce();
      expect(searchListings.mock.calls[0][0].start_at).toBe("2026-12-02T14:45:00.000Z");
      expect(drivingEta).toHaveBeenCalledOnce();
      expect(screen.getByRole("button", { name: he.search.submit })).toBeEnabled();
    });

    it("calculates the arrival first when the search is pressed before the automatic calculation starts", async () => {
      const user = userEvent.setup();
      renderSearchPage();
      await click(user, he.search.calculateArrival); // no destination yet: only sets the origin
      await user.click(screen.getByPlaceholderText(he.search.addressPlaceholder));
      await user.click((await screen.findAllByRole("option"))[0]);
      await click(user, he.search.submit);
      expect(await screen.findByText("Lot a")).toBeInTheDocument();
      await act(() => new Promise((r) => setTimeout(r, 700)));
      expect(screen.getByText("Lot a")).toBeInTheDocument();
      expect(drivingEta).toHaveBeenCalledOnce();
      expect(searchListings).toHaveBeenCalledOnce();
    });

    it("still searches when the calculation fails", async () => {
      let fail!: (e: Error) => void;
      drivingEta.mockReturnValue(new Promise((_r, reject) => { fail = reject; }));
      const { user } = await ready();
      await click(user, he.search.calculateArrival);
      await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
      await click(user, he.search.submit);
      await act(async () => fail(new Error("down")));
      expect(await screen.findByText("Lot a")).toBeInTheDocument();
      expect(searchListings).not.toHaveBeenCalled();
    });

    it("stops waiting for a slow calculation, and its late result does not remove the lots", async () => {
      let finish!: (v: unknown) => void;
      drivingEta.mockReturnValue(new Promise((r) => { finish = r; }));
      const { user, arrival } = await ready();
      await click(user, he.search.calculateArrival);
      await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
      await click(user, he.search.submit);
      expect(await screen.findByText("Lot a", {}, { timeout: 6000 })).toBeInTheDocument();
      await act(async () => finish(route));
      await waitFor(() => expect(arrival).toHaveValue("16:45"));
      expect(screen.getByText("Lot a")).toBeInTheDocument();
    }, 10_000);

    it("keeps the results when the position arrives after them", async () => {
      let locate!: PositionCallback;
      Object.defineProperty(navigator, "geolocation", {
        configurable: true, value: { getCurrentPosition: (ok: PositionCallback) => { locate = ok; } },
      });
      const { user, arrival } = await ready();
      await click(user, he.search.calculateArrival);
      await click(user, he.search.submit);
      expect(await screen.findByText("Lot a")).toBeInTheDocument();
      await act(async () => locate({ coords: { latitude: 31.9, longitude: 34.8 } } as GeolocationPosition));
      await waitFor(() => expect(arrival).toHaveValue("16:45"));
      expect(screen.getByText("Lot a")).toBeInTheDocument();
    });

    it("drops the waiting search when the driver changes the destination", async () => {
      let finish!: (v: unknown) => void;
      drivingEta.mockReturnValueOnce(new Promise((r) => { finish = r; }));
      const { user } = await ready();
      await click(user, he.search.calculateArrival);
      await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
      await click(user, he.search.submit);
      await user.type(screen.getByPlaceholderText(he.search.addressPlaceholder), "x");
      await act(async () => finish(route));
      expect(searchV2Spy).not.toHaveBeenCalled();
      expect(screen.getByRole("button", { name: he.search.submit })).toBeInTheDocument();
    });
  });

  it("refreshes a successful live ETA on explicit recalculation", async () => {
    const { user, arrival } = await ready();
    await click(user, he.search.calculateArrival);
    await waitFor(() => expect(arrival).toHaveValue("16:45"));
    vi.setSystemTime(new Date("2026-12-02T14:10:00Z"));
    drivingEta.mockResolvedValue({ departure_at: "2026-12-02T14:10:00Z", arrival_at: "2026-12-02T15:00:00Z", duration_seconds: 3000, source: "amazon_location_routes" });
    await click(user, he.search.calculateArrival);
    await waitFor(() => expect(arrival).toHaveValue("17:00"));
    expect(drivingEta).toHaveBeenCalledTimes(2);
    expect(drivingEta.mock.calls[1][2]).toBeUndefined();
    expect(screen.getByTestId("driving-duration")).toHaveTextContent(he.arrivalTime.trafficDrivingDuration(50));
  });

  it("ignores a route that returns after the departure changed", async () => {
    let resolve!: (value: unknown) => void;
    drivingEta.mockReturnValueOnce(new Promise((r) => (resolve = r))).mockReturnValue(new Promise(() => {}));
    const { user, arrival, departure } = await ready();
    await click(user, he.search.calculateArrival);
    await waitFor(() => expect(drivingEta).toHaveBeenCalled());
    fireEvent.change(departure, { target: { value: "19:00" } });
    await act(async () => resolve({ arrival_at: "2026-12-02T14:45:00Z", duration_seconds: 2700 }));
    expect(arrival).toHaveValue("19:00");
  });

  it("drops the calculated arrival when the route for new inputs fails", async () => {
    const { user, arrival, departure } = await ready();
    await click(user, he.search.calculateArrival);
    await waitFor(() => expect(arrival).toHaveValue("16:45"));
    drivingEta.mockRejectedValue(new Error("no route"));
    fireEvent.change(departure, { target: { value: "19:00" } });
    expect(await screen.findByText(he.search.routeUnavailable)).toBeInTheDocument();
    expect(arrival).toHaveValue("19:00");
    await click(user, he.search.submit);
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    expect(searchListings).not.toHaveBeenCalled();
  });

  it("shows sanitized route diagnostics in development", async () => {
    const { user } = await ready();
    drivingEta.mockRejectedValueOnce({
      response: {
        status: 502,
        data: {
          error: {
            code: "ROUTES_UNAVAILABLE",
            details: {
              diagnostic_code: "AWS_CREDENTIALS_MISSING",
              correlation_id: "0123456789abcdef0123456789abcdef",
            },
          },
        },
      },
    });

    await click(user, he.search.calculateArrival);

    expect(await screen.findByTestId("route-diagnostic")).toHaveTextContent(
      "AWS_CREDENTIALS_MISSING · 0123456789abcdef0123456789abcdef",
    );
  });

  /* Price filters are intentionally not part of the public search UI. */
  it("keeps a manual arrival hour after the departure when the departure moves past it", async () => {
    const { user, arrival, departure } = await ready();
    fireEvent.change(arrival, { target: { value: "18:00" } });
    fireEvent.change(departure, { target: { value: "19:00" } });
    expect(arrival).toHaveValue("18:00");
    expect(screen.getByText(he.arrivalTime.tomorrow)).toBeInTheDocument();
    await click(user, he.search.submit);
    await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
    expect(searchListings.mock.calls[0][0].start_at).toBe("2026-12-03T16:00:00.000Z");
  });

  it("discards a pending search after the form changes", async () => {
    let resolveSearch!: (value: unknown) => void;
    searchV2Spy.mockReturnValueOnce(new Promise((resolve) => { resolveSearch = resolve; }));
    const { user } = await ready();
    await click(user, he.search.submit);
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    fireEvent.change(screen.getByLabelText(he.arrivalTime.arrival), { target: { value: "18:00" } });
    await act(async () => resolveSearch(makeV2Response([makeRecommendedLot("stale")])));
    expect(screen.queryByText("Lot stale")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: he.search.submit })).not.toBeDisabled();
    searchV2Spy.mockResolvedValue(makeV2Response([makeRecommendedLot("fresh")]));
    await click(user, he.search.submit);
    expect(await screen.findByText("Lot fresh")).toBeInTheDocument();
    expect(searchV2Spy.mock.calls[1][0].max_total_agorot).toBeNull();
  });

  it("discards a pending ETA error after the user manually overrides arrival", async () => {
    let rejectRoute!: (reason: Error) => void;
    drivingEta.mockReturnValueOnce(new Promise((_resolve, reject) => { rejectRoute = reject; }));
    const { user, arrival } = await ready();
    await click(user, he.search.calculateArrival);
    await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
    fireEvent.change(arrival, { target: { value: "18:00" } });
    await act(async () => rejectRoute(new Error("old route")));
    expect(arrival).toHaveValue("18:00");
    expect(screen.queryByText(he.search.routeUnavailable)).not.toBeInTheDocument();
  });

  it("aborts an obsolete ETA request when the driver manually changes arrival", async () => {
    let resolveRoute!: (value: unknown) => void;
    drivingEta.mockReturnValueOnce(new Promise((resolve) => { resolveRoute = resolve; }));
    const { user, arrival } = await ready();
    await click(user, he.search.calculateArrival);
    await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
    const signal = drivingEta.mock.calls[0][3] as AbortSignal | undefined;

    fireEvent.change(arrival, { target: { value: "18:00" } });
    const wasAborted = signal?.aborted ?? false;
    await act(async () => resolveRoute({ arrival_at: "2026-12-02T14:45:00Z", duration_seconds: 2700 }));

    expect(wasAborted).toBe(true);
    expect(arrival).toHaveValue("18:00");
  });

  it("uses the 120 minute internal pricing default without exposing a duration filter", async () => {
    const { user } = await ready();
    await click(user, he.search.submit);
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    expect(searchV2Spy.mock.calls[0][0].duration_minutes).toBe(120);
    expect(searchV2Spy.mock.calls[0][0].exit_at).toBeUndefined();
    expect(screen.queryByLabelText(he.search.parkingDuration)).not.toBeInTheDocument();
  });
});

describe("SearchPage voice search", () => {
  beforeEach(() => {
    listRoutines.mockReset().mockResolvedValue([]);
    listSavedLocations.mockReset().mockResolvedValue([]);
    searchV2Spy.mockReset().mockResolvedValue(makeV2Response());
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset().mockResolvedValue({ arrival_at: "2026-11-29T07:15:00Z", duration_seconds: 4500 });
    interpretSpy.mockReset().mockRejectedValue(new Error("off"));
    transcribeSpy.mockReset();
  });

  it("searches a spoken destination without a confirmation and keeps it when a change is abandoned", async () => {
    transcribeSpy.mockResolvedValue({ request_id: "r", transcript: "תמצא לי חניה ליד שרונה", language: "he-IL" });
    const user = userEvent.setup();
    renderSearchPage();
    await user.click(await screen.findByText("fake-mic"));
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledTimes(1));
    expect(searchV2Spy.mock.calls[0][0]).toMatchObject({ destination: { lat: 32.0719, lon: 34.7872 } });
    expect(screen.getByDisplayValue("שרונה")).toBeInTheDocument();
    // Opening "change" and leaving again must not lose a destination that was set by voice.
    await user.click(screen.getByRole("button", { name: new RegExp(he.search.changeDestination) }));
    await user.tab();
    expect(screen.getByRole("button", { name: he.search.submit })).toBeEnabled();
  });

  it("keeps manual search available and the transcript editable after an unknown destination", async () => {
    transcribeSpy.mockResolvedValue({ request_id: "r", transcript: "חניה ליד הר הצופים", language: "he-IL" });
    const user = userEvent.setup();
    renderSearchPage();
    await user.click(await screen.findByText("fake-mic"));
    expect(await screen.findByText(/לא הצלחנו להבין את היעד/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "חפש חניה" })).not.toBeInTheDocument();
    expect(searchV2Spy).not.toHaveBeenCalled();
    const field = screen.getByDisplayValue("חניה ליד הר הצופים");
    await user.clear(field);
    await user.type(field, "חניה ליד שרונה");
    expect(await screen.findByRole("button", { name: "חפש חניה" })).toBeInTheDocument();
  });

  it("shows a safe message when transcription fails", async () => {
    transcribeSpy.mockRejectedValue(new Error("boom"));
    const user = userEvent.setup();
    renderSearchPage();
    await user.click(await screen.findByText("fake-mic"));
    expect(await screen.findByText(/שירות הקול אינו זמין כרגע/)).toBeInTheDocument();
    expect(screen.queryByText(/boom/)).not.toBeInTheDocument();
  });
});

describe("SearchPage voice follow-ups", () => {
  const lotA = makeRecommendedLot("a", { name: "Alpha Lot", price: { ...makeRecommendedLot("a").price, status: "exact", total_agorot: 2000, tariff_confidence: "verified" } });
  const lotB = makeRecommendedLot("b", { name: "Beta Lot", price: { ...makeRecommendedLot("a").price, status: "exact", total_agorot: 900, tariff_confidence: "verified" } });

  beforeEach(() => {
    listRoutines.mockReset().mockResolvedValue([]);
    listSavedLocations.mockReset().mockResolvedValue([]);
    searchV2Spy.mockReset().mockResolvedValue(makeV2Response([lotA, lotB]));
    searchListings.mockReset().mockResolvedValue([]);
    interpretSpy.mockReset().mockRejectedValue(new Error("off"));
    transcribeSpy.mockReset();
  });

  async function searchSarona(user: ReturnType<typeof userEvent.setup>) {
    transcribeSpy.mockResolvedValueOnce({ request_id: "r", transcript: "חניה ליד שרונה", language: "he-IL" });
    await user.click(await screen.findByText("fake-mic"));
    await screen.findByText("Alpha Lot");
  }
  async function say(user: ReturnType<typeof userEvent.setup>, text: string) {
    transcribeSpy.mockResolvedValueOnce({ request_id: "r", transcript: text, language: "he-IL" });
    await user.click(screen.getByText("fake-mic"));
  }

  it("selects the first result and reads its price", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await searchSarona(user);
    await say(user, "בחר את הראשון");
    expect(await screen.findByText("נבחר: Alpha Lot")).toBeInTheDocument();
    await say(user, "מה המחיר שלו?");
    expect(await screen.findByText(/Alpha Lot: 20/)).toBeInTheDocument();
  });

  it("re-sorts by price when asked for something cheaper", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await searchSarona(user);
    await say(user, "תמצא לי משהו זול יותר");
    expect(await screen.findByText(voiceHe.sortedByPrice)).toBeInTheDocument();
    const names = screen.getAllByText(/^(Alpha|Beta) Lot$/).map((n) => n.textContent);
    expect(names[0]).toBe("Beta Lot");
  });

  it("asks for a selection before navigating and never opens anything on its own", async () => {
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    const user = userEvent.setup();
    renderSearchPage();
    await searchSarona(user);
    await say(user, "נווט אותי לשם");
    expect(await screen.findByText(voiceHe.chooseLotFirst)).toBeInTheDocument();
    await say(user, "בחר את הראשון");
    await screen.findByText("נבחר: Alpha Lot");
    await say(user, "נווט אותי לשם");
    expect(open).not.toHaveBeenCalled();
    await user.click(await screen.findByRole("button", { name: voiceHe.openNavigation }));
    expect(open).toHaveBeenCalledTimes(1);
    open.mockRestore();
  });

  it("has no follow-up context before a search", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await say(user, "בחר את הראשון");
    expect(await screen.findByText(voiceHe.noContext)).toBeInTheDocument();
  });

  it("never acts on booking or cancellation requests", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await searchSarona(user);
    await say(user, "הזמן את הראשון");
    expect(await screen.findByText(voiceHe.unsupportedCommand)).toBeInTheDocument();
    expect(screen.queryByText(/נבחר:/)).not.toBeInTheDocument();
  });

  it("drops the context when the destination changes", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await searchSarona(user);
    await user.type(screen.getByPlaceholderText(he.search.addressPlaceholder), "x");
    await say(user, "בחר את הראשון");
    expect(await screen.findByText(voiceHe.noContext)).toBeInTheDocument();
  });
});

describe("SearchPage one-tap voice trip", () => {
  const originalGeolocation = navigator.geolocation;
  let geolocate: ReturnType<typeof vi.fn>;
  const granted = (ok: PositionCallback) =>
    ok({ coords: { latitude: 32.0853, longitude: 34.7818, accuracy: 25 } } as GeolocationPosition);
  const denied = (_ok: PositionCallback, fail: PositionErrorCallback) =>
    fail({ code: 1, message: "no" } as GeolocationPositionError);

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T14:00:00Z"));
    listRoutines.mockReset().mockResolvedValue([]);
    listSavedLocations.mockReset().mockResolvedValue([]);
    searchV2Spy.mockReset().mockResolvedValue(makeV2Response([makeRecommendedLot("a"), makeRecommendedLot("b")]));
    searchListings.mockReset().mockResolvedValue([]);
    drivingEta.mockReset().mockResolvedValue({ departure_at: "2026-12-02T14:00:00Z", arrival_at: "2026-12-02T14:12:00Z", duration_seconds: 720 });
    interpretSpy.mockReset().mockRejectedValue(new Error("off"));
    transcribeSpy.mockReset().mockResolvedValue({ request_id: "r", transcript: "חניה ליד כיכר דיזנגוף", language: "he-IL" });
    geolocate = vi.fn(granted);
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: { getCurrentPosition: geolocate } });
  });
  afterEach(() => {
    vi.useRealTimers();
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: originalGeolocation });
  });

  async function speakTrip() {
    const user = userEvent.setup();
    renderSearchPage();
    await user.click(await screen.findByText("fake-mic"));
    return user;
  }
  const settle = (ms = 50) => act(() => new Promise<void>((r) => setTimeout(r, ms)));

  it("locates, routes and searches public and private parking from one recording", async () => {
    await speakTrip();
    expect(await screen.findByText("נוסע לכיכר דיזנגוף · נמצאו 2 חניות")).toBeInTheDocument();
    expect(screen.getByDisplayValue("כיכר דיזנגוף")).toBeInTheDocument();
    expect(screen.getByText(he.origin.locatedAt(25))).toBeInTheDocument();
    expect(screen.getByLabelText(he.arrivalTime.arrival)).toHaveValue("16:12");
    expect(drivingEta).toHaveBeenCalledOnce();
    expect(searchV2Spy).toHaveBeenCalledOnce();
    expect(searchV2Spy.mock.calls[0][0]).toMatchObject({ origin: { lat: 32.0853, lon: 34.7818 }, routing_enabled: true });
    expect(searchListings).toHaveBeenCalledOnce();
    expect(searchListings.mock.calls[0][0]).toMatchObject({ start_at: "2026-12-02T14:12:00.000Z", end_at: "2026-12-02T16:12:00.000Z" });
    expect(screen.queryByText(he.search.arrivalUnconfirmed)).not.toBeInTheDocument();
    // Nothing recalculates or searches again afterwards.
    await settle(700);
    expect(drivingEta).toHaveBeenCalledOnce();
    expect(searchV2Spy).toHaveBeenCalledOnce();
    expect(screen.getByText("Lot a")).toBeInTheDocument();
  });

  it("replaces an arrival entered by hand with the calculated one", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    fireEvent.change(await screen.findByLabelText(he.arrivalTime.arrival), { target: { value: "19:00" } });
    await user.click(screen.getByText("fake-mic"));
    await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
    expect(searchListings.mock.calls[0][0].start_at).toBe("2026-12-02T14:12:00.000Z");
    expect(searchV2Spy.mock.calls[0][0].arrival_at).toBeUndefined();
  });

  it("says that it searches near the destination when the location is denied, and offers the one-tap card", async () => {
    geolocate.mockImplementation(denied);
    await speakTrip();
    expect(await screen.findByText(voiceHe.locationFailed)).toBeInTheDocument();
    expect(await screen.findByText(he.search.arrivalUnconfirmed)).toBeInTheDocument();
    expect(screen.getByText("נוסע לכיכר דיזנגוף · נמצאו 2 חניות")).toBeInTheDocument();
    expect(drivingEta).not.toHaveBeenCalled();
    expect(searchListings).not.toHaveBeenCalled();
    expect(searchV2Spy).toHaveBeenCalledOnce();
  });

  it("stops waiting for the position after four seconds and ignores it when it comes late", async () => {
    let locate!: PositionCallback;
    geolocate.mockImplementation((ok: PositionCallback) => { locate = ok; });
    await speakTrip();
    expect(await screen.findByText("נוסע לכיכר דיזנגוף · מחפש חניה…")).toBeInTheDocument();
    expect(searchV2Spy).not.toHaveBeenCalled();
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce(), { timeout: 5000 });
    await act(async () => granted(locate));
    await settle(700);
    expect(drivingEta).not.toHaveBeenCalled();
    expect(searchV2Spy).toHaveBeenCalledOnce();
  }, 10_000);

  it("cancel stops the trip before the search, and nothing runs later", async () => {
    let finish!: (v: unknown) => void;
    drivingEta.mockReturnValue(new Promise((r) => { finish = r; }));
    const user = await speakTrip();
    await waitFor(() => expect(drivingEta).toHaveBeenCalledOnce());
    for (const button of screen.getAllByRole("button", { name: he.search.searching })) expect(button).toBeDisabled();
    await user.click(screen.getByRole("button", { name: he.common.cancel }));
    expect(screen.queryByText(/מחפש חניה…/)).not.toBeInTheDocument();
    await act(async () => finish({ arrival_at: "2026-12-02T14:12:00Z", duration_seconds: 720 }));
    await settle(700);
    expect(searchV2Spy).not.toHaveBeenCalled();
    expect(searchListings).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: he.search.submit })).toBeEnabled();
  });

  it("discards results that arrive after cancel", async () => {
    let finish!: (v: unknown) => void;
    searchV2Spy.mockReturnValue(new Promise((r) => { finish = r; }));
    const user = await speakTrip();
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    await user.click(screen.getByRole("button", { name: he.common.cancel }));
    await act(async () => finish(makeV2Response([makeRecommendedLot("late")])));
    expect(screen.queryByText("Lot late")).not.toBeInTheDocument();
    expect(screen.queryByText(/נמצאו/)).not.toBeInTheDocument();
  });

  it("a destination typed meanwhile wins over the spoken one", async () => {
    let locate!: PositionCallback;
    geolocate.mockImplementation((ok: PositionCallback) => { locate = ok; });
    const user = await speakTrip();
    await screen.findByText("נוסע לכיכר דיזנגוף · מחפש חניה…");
    const field = screen.getByPlaceholderText(he.search.addressPlaceholder);
    await user.clear(field);
    await user.type(field, "שרונה");
    await act(async () => granted(locate));
    await settle(700);
    expect(searchV2Spy).not.toHaveBeenCalled();
    expect(field).toHaveValue("שרונה");
  });

  it("a new recording replaces the trip that is still running", async () => {
    let finishFirst!: (v: unknown) => void;
    searchV2Spy.mockReturnValueOnce(new Promise((r) => { finishFirst = r; }));
    const user = await speakTrip();
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    transcribeSpy.mockResolvedValue({ request_id: "r2", transcript: "חניה ליד שרונה", language: "he-IL" });
    await user.click(screen.getByText("fake-mic"));
    expect(await screen.findByText("נוסע לשרונה · נמצאו 2 חניות")).toBeInTheDocument();
    await act(async () => finishFirst(makeV2Response([makeRecommendedLot("late")])));
    expect(screen.queryByText("Lot late")).not.toBeInTheDocument();
    expect(screen.getByDisplayValue("שרונה")).toBeInTheDocument();
  });

  describe("with a destination that the server chose", () => {
    const answer = (over: object) => ({
      request_id: "r", status: "resolved", label: "כיכר דיזנגוף", latitude: 32.0777, longitude: 34.7745, source: "snapped",
      spoken_as: "בוגרשוב", distance_to_landmark_m: 350, confidence: "low", confirm_recommended: false, candidates: [], ...over,
    });
    const holon = { label: "הרצל 5, חולון", latitude: 32.02, longitude: 34.775 };
    beforeEach(() => { resolveSpy.mockReset(); });

    it("searches near the square for a street, with no click and a note about it", async () => {
      transcribeSpy.mockResolvedValue({ request_id: "r", transcript: "אני רוצה חניה בבוגרשוב", language: "he-IL" });
      resolveSpy.mockResolvedValue(answer({}));
      await speakTrip();
      expect(await screen.findByText("נוסע לכיכר דיזנגוף · נמצאו 2 חניות")).toBeInTheDocument();
      expect(screen.getByText(voiceHe.snapped("בוגרשוב", "כיכר דיזנגוף"))).toBeInTheDocument();
      expect(searchV2Spy).toHaveBeenCalledOnce();
      expect(resolveSpy.mock.calls[0][2]).toEqual({ lat: 32.0853, lon: 34.7818 });
      expect(screen.getByRole("button", { name: new RegExp(he.search.changeDestination) })).toBeInTheDocument();
      expect(screen.queryByText(voiceHe.notThis)).not.toBeInTheDocument();
    });

    it("runs the whole trip again for another candidate, with the spoken preferences and a way back", async () => {
      transcribeSpy.mockResolvedValue({ request_id: "r", transcript: "חניה הכי זולה ליד הרצל 5", language: "he-IL" });
      resolveSpy.mockResolvedValue(answer({ source: "geocoded", spoken_as: null, label: "הרצל 5, תל אביב - יפו", latitude: 32.06315, longitude: 34.77002, candidates: [holon] }));
      const user = await speakTrip();
      await screen.findByText(voiceHe.drivingFound("הרצל 5, תל אביב - יפו", 2));
      expect(screen.getByText(voiceHe.notThis)).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: holon.label }));
      expect(await screen.findByText(voiceHe.drivingFound(holon.label, 2))).toBeInTheDocument();
      expect(searchV2Spy).toHaveBeenCalledTimes(2);
      expect(searchV2Spy.mock.calls[1][0]).toMatchObject({ destination: { lat: 32.02, lon: 34.775 }, origin: { lat: 32.0853, lon: 34.7818 } });
      expect(drivingEta).toHaveBeenCalledTimes(2);
      expect(screen.getByDisplayValue(holon.label)).toBeInTheDocument();
      expect(screen.getByRole("combobox", { name: he.search.sortBy })).toHaveValue("price");
      expect(screen.getByRole("button", { name: "הרצל 5, תל אביב - יפו" })).toBeInTheDocument();
    });

    it("another candidate replaces a search that is still running", async () => {
      let finish!: (v: unknown) => void;
      searchV2Spy.mockReturnValueOnce(new Promise((r) => { finish = r; }));
      transcribeSpy.mockResolvedValue({ request_id: "r", transcript: "חניה ליד הרצל 5", language: "he-IL" });
      resolveSpy.mockResolvedValue(answer({ source: "geocoded", spoken_as: null, label: "הרצל 5, תל אביב - יפו", candidates: [holon] }));
      const user = await speakTrip();
      await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
      await user.click(screen.getByRole("button", { name: holon.label }));
      expect(await screen.findByText(voiceHe.drivingFound(holon.label, 2))).toBeInTheDocument();
      await act(async () => finish(makeV2Response([makeRecommendedLot("late")])));
      expect(screen.queryByText("Lot late")).not.toBeInTheDocument();
    });

    it("does not search in another city than the named one without a yes", async () => {
      transcribeSpy.mockResolvedValue({ request_id: "r", transcript: "חניה בהרצל 5 גבעתיים", language: "he-IL" });
      resolveSpy.mockResolvedValue(answer({ source: "geocoded", spoken_as: null, ...holon, confirm_recommended: true }));
      const user = await speakTrip();
      const confirm = await screen.findByRole("button", { name: voiceHe.confirmSearch });
      expect(searchV2Spy).not.toHaveBeenCalled();
      await user.click(confirm);
      await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
    });
  });

  describe("when nothing was found but not everything was checked", () => {
    it("does not say so when private parking was not searched", async () => {
      geolocate.mockImplementation(denied);
      searchV2Spy.mockResolvedValue(makeV2Response([]));
      await speakTrip();
      expect(await screen.findByText(voiceHe.drivingMissing("כיכר דיזנגוף", voiceHe.privateNeedsArrival))).toBeInTheDocument();
      expect(screen.queryByText(/לא נמצאו חניות/)).not.toBeInTheDocument();
    });

    it("names public parking when that search failed", async () => {
      searchV2Spy.mockRejectedValue(new Error("down"));
      await speakTrip();
      expect(await screen.findByText(voiceHe.drivingMissing("כיכר דיזנגוף", voiceHe.lotsNotChecked))).toBeInTheDocument();
    });

    it("names private parking when that search failed", async () => {
      searchV2Spy.mockResolvedValue(makeV2Response([]));
      searchListings.mockRejectedValue(new Error("down"));
      await speakTrip();
      expect(await screen.findByText(voiceHe.drivingMissing("כיכר דיזנגוף", voiceHe.privateNotChecked))).toBeInTheDocument();
    });

    it("says that nothing was found when both searches answered", async () => {
      searchV2Spy.mockResolvedValue(makeV2Response([]));
      await speakTrip();
      expect(await screen.findByText(voiceHe.drivingFound("כיכר דיזנגוף", 0))).toBeInTheDocument();
    });
  });

  describe("with a spoken arrival time", () => {
    // It is 16:00 in Jerusalem.
    const heard = { intent: "search_parking", confidence: "high", destination_text: "כיכר דיזנגוף", reason: null, follow_up: null, needs_confirmation: false };
    beforeEach(() => {
      transcribeSpy.mockResolvedValue({ request_id: "r", transcript: "חניה ליד כיכר דיזנגוף מחר בשמונה בבוקר", language: "he-IL" });
      interpretSpy.mockResolvedValue({ ...heard, start_at: "2026-12-03T08:00:00+02:00", duration_minutes: 60 });
    });

    it("searches public and private parking for that time and says so", async () => {
      await speakTrip();
      await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
      expect(searchListings.mock.calls[0][0]).toMatchObject({ start_at: "2026-12-03T06:00:00.000Z", end_at: "2026-12-03T07:00:00.000Z" });
      expect(searchV2Spy.mock.calls[0][0]).toMatchObject({ arrival_at: "2026-12-03T06:00:00.000Z", duration_minutes: 60 });
      expect(await screen.findByText(voiceHe.arrivalAt("08:00", true))).toBeInTheDocument();
      expect(screen.getByLabelText(he.arrivalTime.arrival)).toHaveValue("08:00");
      await settle(700);
      expect(searchListings).toHaveBeenCalledOnce();
    });

    describe("when the question about it stayed open", () => {
      // 16:15 today, confirmed at 16:20.
      beforeEach(() => {
        transcribeSpy.mockResolvedValue({ request_id: "r", transcript: "חניה נגישה ליד כיכר דיזנגוף בארבע ורבע", language: "he-IL" });
        interpretSpy.mockResolvedValue({ ...heard, filters: ["accessible"], start_at: "2026-12-02T16:15:00+02:00" });
        drivingEta.mockResolvedValue({ departure_at: "2026-12-02T14:20:00Z", arrival_at: "2026-12-02T14:32:00Z", duration_seconds: 720 });
      });

      async function confirmAt(time: string) {
        const user = userEvent.setup();
        renderSearchPage();
        // An hour entered by hand earlier must not come back in place of the spoken one.
        fireEvent.change(await screen.findByLabelText(he.arrivalTime.arrival), { target: { value: "19:00" } });
        await user.click(screen.getByText("fake-mic"));
        const confirm = await screen.findByRole("button", { name: voiceHe.confirmSearch });
        vi.setSystemTime(new Date(time));
        await user.click(confirm);
        await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
      }

      it("searches for now and says so when the time has passed", async () => {
        await confirmAt("2026-12-02T14:20:00Z");
        expect(await screen.findByText("השעה שביקשת כבר עברה, מחפש לעכשיו")).toBeInTheDocument();
        expect(searchV2Spy.mock.calls[0][0].arrival_at).toBeUndefined();
        expect(drivingEta.mock.calls[0][2]).toBeUndefined();
        expect(searchListings.mock.calls[0][0]).toMatchObject({ start_at: "2026-12-02T14:32:00.000Z", end_at: "2026-12-02T16:32:00.000Z" });
        expect(screen.queryByText(voiceHe.arrivalAt("16:15", false))).not.toBeInTheDocument();
      });

      it("uses now as the arrival when there is no route either", async () => {
        drivingEta.mockRejectedValue(new Error("down"));
        const user = userEvent.setup();
        renderSearchPage();
        await user.click(await screen.findByText("fake-mic"));
        const confirm = await screen.findByRole("button", { name: voiceHe.confirmSearch });
        vi.setSystemTime(new Date("2026-12-02T14:20:00Z"));
        await user.click(confirm);
        await waitFor(() => expect(searchV2Spy).toHaveBeenCalledOnce());
        expect(searchV2Spy.mock.calls[0][0]).toMatchObject({ departure_at: undefined, arrival_at: undefined });
        expect(screen.getByLabelText(he.arrivalTime.arrival)).not.toHaveValue("16:15");
      });

      it("keeps a time that is still ahead", async () => {
        await confirmAt("2026-12-02T14:14:00Z");
        expect(await screen.findByText(voiceHe.arrivalAt("16:15", false))).toBeInTheDocument();
        expect(searchListings.mock.calls[0][0]).toMatchObject({ start_at: "2026-12-02T14:15:00.000Z" });
      });

      it("leaves now even when a later departure was set by hand", async () => {
        const user = userEvent.setup();
        renderSearchPage();
        fireEvent.change(await screen.findByLabelText(he.arrivalTime.departure), { target: { value: "18:00" } });
        await user.click(screen.getByText("fake-mic"));
        const confirm = await screen.findByRole("button", { name: voiceHe.confirmSearch });
        vi.setSystemTime(new Date("2026-12-02T14:20:00Z"));
        await user.click(confirm);
        await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
        expect(drivingEta).toHaveBeenCalledOnce();
        expect(drivingEta.mock.calls[0][2]).toBeUndefined();
        expect(searchListings.mock.calls[0][0]).toMatchObject({ start_at: "2026-12-02T14:32:00.000Z" });
      });
    });

    it("does not keep that time for the next trip, also without a position", async () => {
      const user = await speakTrip();
      await waitFor(() => expect(searchListings).toHaveBeenCalledOnce());
      geolocate.mockImplementation(denied);
      transcribeSpy.mockResolvedValue({ request_id: "r2", transcript: "חניה ליד שרונה", language: "he-IL" });
      await user.click(screen.getByText("fake-mic"));
      await waitFor(() => expect(searchV2Spy).toHaveBeenCalledTimes(2));
      expect(searchV2Spy.mock.calls[1][0].arrival_at).toBeUndefined();
      expect(searchListings).toHaveBeenCalledOnce();
    });
  });

  describe("with a sort order", () => {
    const priced = (id: string, agorot: number, meters: number) => makeRecommendedLot(id, {
      price: { ...makeRecommendedLot(id).price, status: "exact", total_agorot: agorot, tariff_confidence: "verified" },
      walking: { duration_seconds: meters, distance_meters: meters, status: "exact", provider: null },
    });
    const order = () => screen.getAllByText(/^Lot [ab]$/).map((n) => n.textContent);
    const hear = (transcript: string) => {
      transcribeSpy.mockResolvedValue({ request_id: "r", transcript, language: "he-IL" });
      interpretSpy.mockResolvedValue({ intent: "search_parking", confidence: "high", destination_text: "כיכר דיזנגוף", reason: null, follow_up: null, needs_confirmation: false });
    };
    beforeEach(() => { searchV2Spy.mockResolvedValue(makeV2Response([priced("a", 3000, 100), priced("b", 900, 400)])); });

    it("sorts the results of the new destination by price and says so", async () => {
      hear("אני נוסע לכיכר דיזנגוף תמצא לי את החניה הכי זולה");
      await speakTrip();
      expect(await screen.findByText("ממוין לפי מחיר")).toBeInTheDocument();
      expect(order()).toEqual(["Lot b", "Lot a"]);
      expect(screen.getByRole("combobox", { name: he.search.sortBy })).toHaveValue("price");
    });

    it("sorts by walking distance and says so", async () => {
      searchV2Spy.mockResolvedValue(makeV2Response([priced("b", 900, 400), priced("a", 3000, 100)]));
      hear("אני נוסע לכיכר דיזנגוף תמצא לי את החניה הכי קרובה");
      await speakTrip();
      expect(await screen.findByText("ממוין לפי מרחק")).toBeInTheDocument();
      expect(order()).toEqual(["Lot a", "Lot b"]);
    });

    it("sorts private parking as well", async () => {
      const listing = (id: string, total: string) => ({
        id, lat: 32.07, lon: 34.77, city: "tel_aviv", access_type: "open", package_type: "hourly", distance_m: 100, total,
        listing_metadata: { title: `Private ${id}` }, images: [],
      });
      searchListings.mockResolvedValue([listing("x", "40.00"), listing("y", "9.50")]);
      hear("אני נוסע לכיכר דיזנגוף תמצא לי את החניה הכי זולה");
      await speakTrip();
      await screen.findByText("ממוין לפי מחיר");
      const titles = screen.getAllByText(/^Private [xy]$/).map((n) => n.textContent);
      expect(titles).toEqual(["Private y", "Private x"]);
    });

    it("does not claim an order that the data cannot give", async () => {
      searchV2Spy.mockResolvedValue(makeV2Response([makeRecommendedLot("a"), makeRecommendedLot("b")]));
      hear("אני נוסע לכיכר דיזנגוף תמצא לי את החניה הכי זולה");
      await speakTrip();
      expect(await screen.findByText(voiceHe.notSorted("price"))).toBeInTheDocument();
      expect(screen.queryByText("ממוין לפי מחיר")).not.toBeInTheDocument();
    });

    it("says nothing about order without results or without a request for one", async () => {
      searchV2Spy.mockResolvedValue(makeV2Response([]));
      hear("אני נוסע לכיכר דיזנגוף תמצא לי את החניה הכי זולה");
      await speakTrip();
      await screen.findByText(voiceHe.drivingFound("כיכר דיזנגוף", 0));
      expect(screen.queryByText(/ממוין|למיין/)).not.toBeInTheDocument();
    });
  });

  it("falls back to public parking and the card when the route fails", async () => {
    drivingEta.mockRejectedValue(new Error("down"));
    await speakTrip();
    expect(await screen.findByText(he.search.arrivalUnconfirmed)).toBeInTheDocument();
    await settle(700);
    expect(searchListings).not.toHaveBeenCalled();
    expect(screen.getByText("Lot a")).toBeInTheDocument();
  });

  it("clears the status when the search itself fails", async () => {
    searchV2Spy.mockRejectedValue(new Error("down"));
    searchListings.mockRejectedValue(new Error("down"));
    await speakTrip();
    expect(await screen.findByRole("alert")).toHaveTextContent(he.search.bothFailed);
    expect(screen.queryByText(/מחפש חניה…/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: he.search.submit })).toBeEnabled();
  });
});
