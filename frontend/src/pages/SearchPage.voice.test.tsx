import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthProvider";
import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { navigateUrl, PLACES } from "../lib/places";
import { formatParkingPriceShort } from "../lib/parkingPresentation";
import { SearchPage } from "./SearchPage";

const searchV2Spy = vi.fn();
const searchListings = vi.fn();
const transcribe = vi.fn();

vi.mock("../api/services", () => ({
  routinesApi: { list: () => Promise.resolve([]), create: vi.fn(), remove: vi.fn() },
  savedLocationsApi: { list: () => Promise.resolve([]), create: vi.fn(), remove: vi.fn() },
  lotsApi: { searchV2: (p: unknown) => searchV2Spy(p), drivingEta: vi.fn() },
  savedLotsApi: { list: () => Promise.resolve([]), save: vi.fn(), remove: vi.fn() },
  marketplaceApi: { searchListings: (p: unknown) => searchListings(p) },
  voiceApi: { transcribe: (r: unknown) => transcribe(r) },
}));
vi.mock("../components/Map", () => ({
  Map: () => <div data-testid="map" />,
  MARKER_COLORS: { AVAILABLE: "", LIMITED: "", FULL: "", UNKNOWN: "", PRIVATE: "" },
}));

// Hebrew test strings are written as Unicode escapes (repo rule: English-only source).
const SAY_SARONA = "\u05ea\u05de\u05e6\u05d0 \u05dc\u05d9 \u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05e9\u05e8\u05d5\u05e0\u05d4";
const SAY_MARKET = "\u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05e9\u05d5\u05e7";
const SAY_PAY = "\u05ea\u05e9\u05dc\u05dd \u05e2\u05dc \u05d4\u05d7\u05e0\u05d9\u05d4";
const SAY_BOOKINGS = "\u05ea\u05e8\u05d0\u05d4 \u05dc\u05d9 \u05d0\u05ea \u05d4\u05d4\u05d6\u05de\u05e0\u05d5\u05ea \u05e9\u05dc\u05d9";
const place = (id: string) => PLACES.find((p) => p.id === id)!;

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

class FakeMediaRecorder {
  static isTypeSupported = () => true;
  state: "inactive" | "recording" = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  onerror: (() => void) | null = null;
  start() { this.state = "recording"; }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["audio"], { type: this.mimeType }) });
    this.onstop?.();
  }
}

function renderSearchPage() {
  return render(
    <AuthProvider>
      <MemoryRouter>
        <Routes>
          <Route path="/" element={<SearchPage />} />
          <Route path="/bookings" element={<div>BOOKINGS PAGE</div>} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  );
}

async function recordAndTranscribe(user: ReturnType<typeof userEvent.setup>, text: string) {
  transcribe.mockResolvedValue({ transcript: text });
  await user.click(screen.getByRole("button", { name: he.voice.startAria }));
  await user.click(await screen.findByRole("button", { name: he.voice.stop }));
  return screen.findByLabelText(he.voice.transcriptLabel);
}

describe("SearchPage voice search", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T14:00:00Z"));
    vi.stubEnv("VITE_VOICE_ENABLED", "true");
    vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
    const stream = { getTracks: () => [{ stop: vi.fn() }] } as unknown as MediaStream;
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia: () => Promise.resolve(stream) },
      configurable: true,
    });
    searchV2Spy.mockReset().mockResolvedValue(makeV2Response([makeRecommendedLot("lotA")]));
    searchListings.mockReset().mockResolvedValue([]);
    transcribe.mockReset();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("hides the voice button unless the feature flag is on", () => {
    vi.stubEnv("VITE_VOICE_ENABLED", "false");
    renderSearchPage();
    expect(screen.queryByRole("button", { name: he.voice.startAria })).not.toBeInTheDocument();
  });

  it("searches with the confirmed place and shows the results", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await recordAndTranscribe(user, SAY_SARONA);
    expect(searchV2Spy).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: he.voice.confirmDestination }));

    const sarona = place("sarona");
    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledTimes(1));
    expect(searchV2Spy.mock.calls[0][0]).toMatchObject({ destination: { lat: sarona.lat, lon: sarona.lon } });
    expect(await screen.findAllByTestId("recommended-lot-card")).toHaveLength(1);
    expect(screen.getByPlaceholderText(he.search.addressPlaceholder)).toHaveValue(sarona.name);
  });

  it("searches only after the user picks one of several places", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await recordAndTranscribe(user, SAY_MARKET);
    expect(searchV2Spy).not.toHaveBeenCalled();

    const carmel = place("carmel");
    await user.click(screen.getByRole("button", { name: carmel.name }));

    await waitFor(() => expect(searchV2Spy).toHaveBeenCalledTimes(1));
    expect(searchV2Spy.mock.calls[0][0]).toMatchObject({ destination: { lat: carmel.lat, lon: carmel.lon } });
  });

  it("keeps the transcript and shows an error when the search fails", async () => {
    searchV2Spy.mockRejectedValue(new Error("down"));
    const user = userEvent.setup();
    renderSearchPage();
    await recordAndTranscribe(user, SAY_SARONA);

    await user.click(screen.getByRole("button", { name: he.voice.confirmDestination }));

    expect(await screen.findByText(new RegExp(he.search.bothFailed))).toBeInTheDocument();
    expect(screen.getByLabelText(he.voice.transcriptLabel)).toHaveValue(SAY_SARONA);
    expect(screen.queryAllByTestId("recommended-lot-card")).toHaveLength(0);
  });

  it("does not search or book for a payment command", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await recordAndTranscribe(user, SAY_PAY);

    expect(screen.getByText(he.voice.transactionNeedsScreen)).toBeInTheDocument();
    await act(async () => { await Promise.resolve(); });
    expect(searchV2Spy).not.toHaveBeenCalled();
  });

  describe("follow-up commands on the current results", () => {
    const base = makeRecommendedLot("base");
    const verified = (agorot: number) => ({
      ...base.price,
      status: "exact" as const,
      total_agorot: agorot,
      tariff_confidence: "verified" as const,
      unavailable_reason: null,
      limitations: [],
    });
    const walk = (distance: number) =>
      ({ ...base.walking, distance_meters: distance }) as RecommendedLot["walking"];
    const lotA = makeRecommendedLot("a", { name: "Lot A", lat: 32.001, lon: 34.001, price: verified(4000), walking: walk(600) });
    const lotB = makeRecommendedLot("b", { name: "Lot B", lat: 32.002, lon: 34.002, price: verified(1500), walking: walk(900) });
    const lotC = makeRecommendedLot("c", { name: "Lot C", lat: 32.003, lon: 34.003, walking: walk(300) });

    const names = () =>
      screen.getAllByTestId("recommended-lot-card").map((card) => /Lot [ABC]/.exec(card.textContent ?? "")?.[0]);

    async function say(user: ReturnType<typeof userEvent.setup>, text: string) {
      transcribe.mockResolvedValue({ transcript: text });
      await user.click(screen.getByRole("button", { name: he.voice.startAria }));
      await user.click(await screen.findByRole("button", { name: he.voice.stop }));
      await waitFor(() => expect(screen.getByLabelText(he.voice.transcriptLabel)).toHaveValue(text));
    }

    async function searchSarona(user: ReturnType<typeof userEvent.setup>) {
      searchV2Spy.mockResolvedValue(makeV2Response([lotA, lotB, lotC]));
      await say(user, SAY_SARONA);
      await user.click(screen.getByRole("button", { name: he.voice.confirmDestination }));
      await waitFor(() => expect(names()).toEqual(["Lot A", "Lot B", "Lot C"]));
    }

    it("sorts by price with unverified prices last, then by walking distance", async () => {
      const user = userEvent.setup();
      renderSearchPage();
      await searchSarona(user);

      await say(user, "find cheaper parking");
      expect(screen.getByText(he.voice.followUp.sortedByPrice)).toBeInTheDocument();
      expect(screen.getByLabelText(he.search.sortBy)).toHaveValue("price");
      expect(names()).toEqual(["Lot B", "Lot A", "Lot C"]);

      await say(user, "find something closer");
      expect(screen.getByText(he.voice.followUp.sortedByDistance)).toBeInTheDocument();
      expect(names()).toEqual(["Lot C", "Lot A", "Lot B"]);
      expect(searchV2Spy).toHaveBeenCalledTimes(1);
    });

    it("keeps the search context: selects the first visible lot, reads its price and offers navigation", async () => {
      const user = userEvent.setup();
      renderSearchPage();
      await searchSarona(user);

      await say(user, "what is the price");
      expect(screen.getByText(he.voice.followUp.noSelection)).toBeInTheDocument();

      await say(user, "find cheaper parking");
      await say(user, "select the first parking lot");
      expect(screen.getByText(he.voice.followUp.selectedFirst("Lot B"))).toBeInTheDocument();
      expect(screen.getAllByTestId("recommended-lot-card")[0]).toHaveClass("selected");

      await say(user, "what is the price");
      expect(screen.getByText(he.voice.followUp.price("Lot B", formatParkingPriceShort(lotB)))).toBeInTheDocument();

      await say(user, "navigate there");
      const link = screen.getByRole("link", { name: he.voice.followUp.navigateAction });
      expect(link).toHaveAttribute("href", navigateUrl(lotB.lat, lotB.lon));
      expect(link).toHaveAttribute("target", "_blank");
      expect(searchV2Spy).toHaveBeenCalledTimes(1);
    });

    it("says there is nothing to act on before any search", async () => {
      const user = userEvent.setup();
      renderSearchPage();
      await say(user, "find cheaper parking");
      expect(screen.getByText(he.voice.followUp.noResults)).toBeInTheDocument();
      expect(searchV2Spy).not.toHaveBeenCalled();
    });

    it("opens the bookings page only after the user taps", async () => {
      const user = userEvent.setup();
      renderSearchPage();
      await say(user, SAY_BOOKINGS);
      expect(screen.queryByText("BOOKINGS PAGE")).not.toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: he.voice.followUp.bookingsAction }));

      expect(await screen.findByText("BOOKINGS PAGE")).toBeInTheDocument();
    });
  });
});

