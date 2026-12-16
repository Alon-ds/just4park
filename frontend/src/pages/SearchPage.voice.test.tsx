import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthProvider";
import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { PLACES } from "../lib/places";
import { SearchPage } from "./SearchPage";

const searchV2Spy = vi.fn();
const searchListings = vi.fn();
const transcribe = vi.fn();

vi.mock("../api/services", () => ({
  routinesApi: { list: () => Promise.resolve([]), create: vi.fn(), remove: vi.fn() },
  savedLocationsApi: { list: () => Promise.resolve([]), create: vi.fn(), remove: vi.fn() },
  lotsApi: { searchV2: (p: unknown) => searchV2Spy(p), drivingEta: vi.fn() },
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
  return render(<SearchPage />, {
    wrapper: ({ children }) => (
      <AuthProvider>
        <MemoryRouter>{children}</MemoryRouter>
      </AuthProvider>
    ),
  });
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

  it("does not search for an unsupported command", async () => {
    const user = userEvent.setup();
    renderSearchPage();
    await recordAndTranscribe(user, SAY_BOOKINGS);

    expect(screen.getByText(he.voice.commandUnsupported)).toBeInTheDocument();
    await act(async () => { await Promise.resolve(); });
    expect(searchV2Spy).not.toHaveBeenCalled();
  });
});
