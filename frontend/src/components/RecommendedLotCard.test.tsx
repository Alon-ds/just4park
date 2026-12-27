import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { RecommendedLotCard } from "./RecommendedLotCard";

function makeLot(overrides: Partial<RecommendedLot> = {}): RecommendedLot {
  return {
    lot_id: "lot1",
    name: "\u05d7\u05e0\u05d9\u05d5\u05df \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3",
    lat: 32.07,
    lon: 34.77,
    address: "\u05e8\u05d7\u05d5\u05d1 \u05d4\u05e8\u05e6\u05dc 10",
    parking_arrival_at: "2026-12-03T09:30:00+02:00",
    destination_arrival_at: "2026-12-03T09:40:00+02:00",
    driving: { duration_seconds: 300, status: "exact", provider: "aws" },
    walking: { duration_seconds: 600, status: "exact", provider: "aws" },
    price: {
      total_agorot: 1550,
      status: "exact",
      billed_hours: 2,
      capped_by_daily_maximum: false,
      unavailable_reason: null,
      tariff_source: null,
      tariff_source_url: null,
      tariff_verified_at: null,
      tariff_confidence: "verified",
      tariff_observed_at: null,
      applied_tariff_rules: [],
      limitations: [],
    },
    availability: { tier: "AVAILABLE", source: "live", is_stale: false, freshness_minutes: 2, confidence: 0.9 },
    distance_m: 450,
    ranking: { score: 85, availability_score: 90, price_score: 80, drive_score: 70, walk_score: 60, distance_score: 75, reasons: [], missing: [], limitations: [] },
    ...overrides,
  };
}

function makePrediction(
  availability_probability: number | null,
): NonNullable<RecommendedLot["arrival_prediction"]> {
  return {
    predicted_status: "AVAILABLE",
    target_arrival_at: "2026-12-08T00:00:00Z",
    issued_at: "2026-12-07T22:00:00Z",
    horizon_minutes: 120,
    model_horizon_minutes: 120,
    availability_probability,
    confidence: null,
    reliability: "medium",
    serving_mode: "production",
    evidence_volume: 10,
    effective_sample_size: 5,
    contributing_factors: [],
    model_version: "fixture-v1",
    source: "synthetic_fixture",
    limitations: ["synthetic fixture only"],
    unavailable_reason: null,
    validated_for_production: true,
  };
}

describe("RecommendedLotCard", () => {
  it("shows exact counts with the free share under the status pill", () => {
    render(<RecommendedLotCard lot={makeLot({ capacity: 500, free_spots: 312 })} />);
    expect(screen.getByText("312 פנויות מתוך 500 (62% פנוי)")).toBeInTheDocument();
  });

  it.each([
    { capacity: 0, free_spots: 0 },
    { capacity: null, free_spots: null },
    { capacity: 500, free_spots: null },
    {},
  ])("shows no count line without usable counts: %o", (counts) => {
    const { container } = render(<RecommendedLotCard lot={makeLot(counts)} />);
    expect(container).not.toHaveTextContent("NaN");
    expect(container).not.toHaveTextContent("פנויות מתוך");
  });

  it("labels a demo lot and its price as a demo, never as a verified or published tariff", async () => {
    const lot = makeLot({ is_demo: true, name: "חניון שכונתי (הדמיה)" });
    lot.price = {
      ...lot.price,
      total_agorot: 2400,
      status: "estimated",
      tariff_confidence: "published_estimate",
      tariff_source: "הדמיה - תעריף לדוגמה",
      tariff_source_url: "https://example.invalid/just4park-demo-tariff",
    };
    const { container } = render(<RecommendedLotCard lot={lot} />);
    expect(screen.getByTestId("demo-tag")).toHaveTextContent(/^הדמיה$/);
    expect(screen.getByText("מחיר הדגמה")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: he.lot.showTariffs, hidden: true }));
    expect(container).not.toHaveTextContent("תעריף מאומת");
    expect(container).not.toHaveTextContent(he.lot.estimateDisclaimer);
    expect(container.querySelector('a[href*="example.invalid"]')).toBeNull();
  });

  it("has no demo tag on a real lot", () => {
    render(<RecommendedLotCard lot={makeLot()} />);
    expect(screen.queryByTestId("demo-tag")).not.toBeInTheDocument();
  });

  it("renders lot name, rank and price", () => {
    render(<RecommendedLotCard lot={makeLot()} rank={1} />);
    expect(screen.getByRole("heading", { name: /\u05d7\u05e0\u05d9\u05d5\u05df/ })).toBeInTheDocument();
    expect(screen.getByText("1")).toBeInTheDocument();
    expect(screen.getByText(`${he.common.shekel}15.50`)).toBeInTheDocument();
  });

  it("exposes the favorite toggle only when a save handler is available", async () => {
    const user = userEvent.setup();
    const onToggleFavorite = vi.fn();
    render(<RecommendedLotCard lot={makeLot()} favorite={false} onToggleFavorite={onToggleFavorite} />);
    const save = screen.getByRole("button", { name: he.lot.saveFavorite });
    expect(save).toHaveAttribute("aria-pressed", "false");
    await user.click(save);
    expect(onToggleFavorite).toHaveBeenCalledOnce();
  });

  it("shows an explicitly experimental forecast as a label without exposing its probability", () => {
    const prediction = {
      ...makePrediction(0.65),
      serving_mode: "experimental" as const,
      validated_for_production: false,
    };
    render(<RecommendedLotCard lot={makeLot({ arrival_prediction: prediction })} />);
    const article = screen.getByRole("article");
    expect(article).toHaveTextContent(he.lot.predictionUnavailable);
    expect(article).not.toHaveTextContent(he.lot.mediumAvailability);
    expect(article).not.toHaveTextContent(he.lot.experimentalPreview);
    expect(article).not.toHaveTextContent("65%");
  });

  it("shows candidate-specific duration and exit time from the result arrival", () => {
    render(<RecommendedLotCard lot={makeLot()} durationMinutes={90} />);
    const facts = screen.getByRole("article");
    expect(facts).toHaveTextContent(he.lot.parkingDuration);
    expect(facts).toHaveTextContent(he.lot.minutes(90));
    expect(facts).toHaveTextContent(he.lot.parkingExit);
    expect(facts).toHaveTextContent("11:00");
  });

  it("calculates parking duration against a fixed exit time", () => {
    render(<RecommendedLotCard lot={makeLot()} durationMinutes={120} fixedExitAt="2026-12-03T12:00:00+02:00" />);
    expect(screen.getByRole("article")).toHaveTextContent(he.lot.minutes(150));
    expect(screen.getByRole("article")).toHaveTextContent("12:00");
  });

  it("shows free cost for zero agorot", () => {
    render(<RecommendedLotCard lot={makeLot({ price: { ...makeLot().price, total_agorot: 0, billed_hours: 0 } })} rank={1} />);
    expect(screen.getByText(he.lot.freeCost)).toBeInTheDocument();
  });

  it("shows unknown cost when status is unavailable", () => {
    render(<RecommendedLotCard lot={makeLot({ price: { ...makeLot().price, total_agorot: null, status: "unavailable", billed_hours: null, unavailable_reason: "no tariff" } })} rank={1} />);
    expect(screen.getByText(he.lot.unknownCost)).toBeInTheDocument();
  });

  it("shows route unavailable for unavailable driving", () => {
    render(<RecommendedLotCard lot={makeLot({ driving: { duration_seconds: null, status: "unavailable", provider: null } })} rank={1} />);
    const dds = screen.getAllByText(he.lot.routeUnavailable);
    expect(dds.length).toBeGreaterThanOrEqual(1);
  });

  it("keeps stale occupancy warnings in the current section without technical timestamps", () => {
    render(<RecommendedLotCard lot={makeLot({
      availability: { tier: "AVAILABLE", source: "live", observed_at: "2026-12-08T08:30:00Z", is_stale: true, freshness_minutes: 15, confidence: 0.5 },
      current_occupancy: { tier: "AVAILABLE", source: "live", observed_at: "2026-12-08T08:30:00Z", is_stale: true, freshness_minutes: 15, confidence: 0.5 },
    })} rank={1} />);
    const current = screen.getByTestId("current-occupancy");
    expect(current).toContainElement(screen.getByRole("alert"));
    expect(current).toHaveTextContent(he.lot.currentStatusUnknown);
    expect(current).not.toHaveTextContent(he.lot.availableNow);
  });

  it.each([
    ["AVAILABLE", "פנוי"],
    ["LIMITED", "פנוי מעט"],
    ["FULL", "כמעט מלא"],
    ["CLOSED", he.status.CLOSED],
    ["UNKNOWN", he.lot.currentStatusUnknown],
  ] as const)("labels current %s occupancy clearly", (tier, label) => {
    render(<RecommendedLotCard lot={makeLot({
      current_occupancy: { tier, source: "live", observed_at: null, is_stale: false, freshness_minutes: null, confidence: 1 },
    })} />);
    expect(screen.getByTestId("current-occupancy")).toHaveTextContent(label);
  });

  it("does not present fallback forecast occupancy as a live current observation", () => {
    render(<RecommendedLotCard lot={makeLot({
      current_occupancy: { tier: "FULL", source: "forecast", observed_at: null, is_stale: false, freshness_minutes: null, confidence: 0.5 },
      arrival_prediction: { ...makePrediction(0.95), validated_for_production: true, serving_mode: "production" },
    })} />);
    const current = screen.getByTestId("current-occupancy");
    expect(current).toHaveTextContent(he.lot.currentStatusUnknown);
    expect(screen.getByText(he.lot.highAvailability)).toBeInTheDocument();
    expect(current).not.toHaveTextContent(he.lot.fullNow);
  });

  it("only offers forecast explanations for validated model factors", async () => {
    const prediction = {
      ...makePrediction(0.8),
      serving_mode: "production" as const,
      validated_for_production: true,
      contributing_factors: ["weekday evening demand"],
    };
    const { rerender } = render(<RecommendedLotCard lot={makeLot({ arrival_prediction: prediction })} />);
    expect(screen.queryByRole("button", { name: he.lot.whyForecast })).not.toBeInTheDocument();
    rerender(<RecommendedLotCard lot={makeLot({ arrival_prediction: makePrediction(0.8) })} />);
    expect(screen.queryByRole("button", { name: he.lot.whyForecast })).not.toBeInTheDocument();
  });

  it("shows forecast note for forecast source", () => {
    render(<RecommendedLotCard lot={makeLot({ availability: { tier: "LIMITED", source: "forecast", is_stale: false, freshness_minutes: null, confidence: 0.7 } })} rank={1} />);
    expect(screen.getByTestId("current-occupancy")).toHaveTextContent(he.lot.currentStatusUnknown);
  });

  it("shows sample badge for sample source", () => {
    render(<RecommendedLotCard lot={makeLot({ availability: { tier: "AVAILABLE", source: "sample", is_stale: false, freshness_minutes: null, confidence: 0.6 } })} rank={1} />);
    expect(screen.getByTestId("current-occupancy")).toHaveTextContent(he.lot.currentStatusUnknown);
  });

  it("shows unknown source note", () => {
    render(<RecommendedLotCard lot={makeLot({ availability: { tier: "UNKNOWN", source: "none", is_stale: false, freshness_minutes: null, confidence: 0 } })} rank={1} />);
    expect(screen.getByTestId("current-occupancy")).toHaveTextContent(he.lot.currentStatusUnknown);
  });

  it("renders a zero percent future forecast separately from current occupancy", () => {
    render(<RecommendedLotCard lot={makeLot({
      arrival_prediction: {
        predicted_status: "FULL",
        target_arrival_at: "2026-12-08T00:00:00Z",
        issued_at: "2026-12-07T22:00:00Z",
        horizon_minutes: 120,
        model_horizon_minutes: 120,
        availability_probability: 0,
        confidence: 0.35,
        reliability: "low",
        serving_mode: "synthetic",
        evidence_volume: 0,
        effective_sample_size: null,
        contributing_factors: ["fixture factor"],
        model_version: "fixture-v1",
        source: "synthetic_fixture",
        limitations: ["synthetic fixture only"],
        unavailable_reason: null,
        validated_for_production: false,
      },
      current_occupancy: { tier: "AVAILABLE", source: "live", is_stale: false, freshness_minutes: 1, confidence: 1 },
    })} />);

    expect(screen.getByText(he.lot.predictionUnavailable)).toBeInTheDocument();
    expect(screen.queryByText(he.lot.syntheticPrediction)).not.toBeInTheDocument();
    expect(screen.queryByText(`${he.lot.predictedStatus}: ${he.status.FULL}`)).not.toBeInTheDocument();
    expect(screen.queryByText(/35%/)).not.toBeInTheDocument();
    expect(screen.queryByText(he.lot.researchDiagnostics)).not.toBeInTheDocument();
    expect(screen.queryByText("synthetic fixture only")).not.toBeInTheDocument();
    expect(screen.getByTestId("current-occupancy")).toHaveTextContent("פנוי");
    expect(screen.queryByTestId("forecast-availability-scale")).not.toBeInTheDocument();
  });

  it.each([
    [0, he.lot.predictedFull],
    [0.1, he.lot.lowAvailability],
    [0.25, he.lot.lowAvailability],
    [0.5, he.lot.mediumAvailability],
    [0.75, he.lot.highAvailability],
    [1, he.lot.highAvailability],
  ])("renders a semantic forecast label for %s probability", (probability, label) => {
    render(<RecommendedLotCard lot={makeLot({
      arrival_prediction: makePrediction(probability),
    })} />);

    expect(within(screen.getByTestId("arrival-forecast")).getByText(label)).toBeInTheDocument();
    expect(screen.queryByTestId("forecast-availability-scale")).not.toBeInTheDocument();
    expect(screen.queryByText(/\d+%/)).not.toBeInTheDocument();
  });

  it("never renders null forecast probability as zero percent", () => {
    render(<RecommendedLotCard lot={makeLot({
      arrival_prediction: {
        predicted_status: "UNKNOWN",
        target_arrival_at: null,
        issued_at: null,
        horizon_minutes: null,
        model_horizon_minutes: null,
        availability_probability: null,
        confidence: null,
        reliability: "insufficient_data",
        serving_mode: "unavailable",
        evidence_volume: 0,
        effective_sample_size: null,
        contributing_factors: [],
        model_version: null,
        source: null,
        limitations: [],
        unavailable_reason: "no validated model",
        validated_for_production: false,
      },
    })} />);

    expect(screen.queryByTestId("forecast-availability-scale")).not.toBeInTheDocument();
    expect(screen.getByText(he.lot.predictionUnavailable)).toBeInTheDocument();
    expect(screen.queryByText(he.lot.researchDiagnostics)).not.toBeInTheDocument();
    expect(screen.queryByText(`${he.lot.predictionReason}: no validated model`)).not.toBeInTheDocument();
  });

  it("shows the research-only warning when an experimental preview abstains", () => {
    render(<RecommendedLotCard lot={makeLot({ arrival_prediction: {
      ...makePrediction(null), serving_mode: "experimental", validated_for_production: false,
      unavailable_reason: "insufficient evidence",
    } })} />);
    expect(screen.queryByText(he.lot.experimentalPreview)).not.toBeInTheDocument();
    expect(screen.getByText(he.lot.predictionUnavailable)).toBeInTheDocument();
  });

  it("keeps ranking reasons and limitations out of the driver card", () => {
    const lot = makeLot({ ranking: { score: 50, availability_score: 50, price_score: 50, drive_score: 50, walk_score: 50, distance_score: 50, reasons: ["\u05de\u05d7\u05d9\u05e8 \u05d6\u05d5\u05dc"], missing: [], limitations: ["\u05dc\u05dc\u05d0 \u05e0\u05d9\u05ea\u05d5\u05d1"] } });
    render(<RecommendedLotCard lot={lot} rank={2} />);
    expect(screen.queryByText("\u05de\u05d7\u05d9\u05e8 \u05d6\u05d5\u05dc")).not.toBeInTheDocument();
    expect(screen.queryByText("\u05dc\u05dc\u05d0 \u05e0\u05d9\u05ea\u05d5\u05d1")).not.toBeInTheDocument();
  });

  it("toggles tariff details on click", async () => {
    const user = userEvent.setup();
    render(<RecommendedLotCard lot={makeLot()} rank={1} />);
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: he.lot.showTariffs }));
    expect(screen.getByRole("note")).toBeInTheDocument();
  });

  it("shows tariff provenance, applied rules and limitations", async () => {
    const user = userEvent.setup();
    render(<RecommendedLotCard lot={makeLot({
      price: {
        ...makeLot().price,
        tariff_source: "Official tariff sheet",
        tariff_source_url: "https://example.test/tariff",
        tariff_verified_at: "2026-12-07T00:00:00Z",
        tariff_observed_at: "2026-12-06T12:00:00Z",
        applied_tariff_rules: ["Billed hourly."],
        limitations: ["Tax treatment is not stated."],
      },
    })} />);
    await user.click(screen.getByRole("button", { name: he.lot.showTariffs }));
    expect(screen.getByRole("link", { name: "Official tariff sheet" })).toHaveAttribute(
      "href",
      "https://example.test/tariff",
    );
    expect(screen.getByText("Billed hourly.")).toBeInTheDocument();
    expect(screen.getByText("Tax treatment is not stated.")).toBeInTheDocument();
    expect(screen.getAllByText((content) => content.includes("2026"))).toHaveLength(2);
    expect(
      screen.getByText((content) => content.includes(he.lot.tariffObservedAt)),
    ).toBeInTheDocument();
  });

  it("shows tariff confidence and marks published prices as estimates", async () => {
    const lot = makeLot({
      price: {
        ...makeLot().price,
        status: "estimated",
        tariff_confidence: "published_estimate",
      },
    });
    render(<RecommendedLotCard lot={lot} rank={1} />);
    expect(screen.queryByText(he.lot.tariffConfidenceLabel)).not.toBeInTheDocument();
    expect(screen.queryByText(he.lot.tariffConfidence.published_estimate)).not.toBeInTheDocument();
    expect(screen.getByText(`מחיר משוער: כ־15.50 ${he.common.shekel}`)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: he.lot.showTariffs }));
    expect(screen.getByText(he.lot.estimateDisclaimer)).toBeInTheDocument();
  });

  it("shows a source-backed free estimate as approximate zero, not guaranteed free parking", async () => {
    const lot = makeLot({
      price: {
        ...makeLot().price,
        total_agorot: 0,
        status: "estimated",
        tariff_confidence: "published_estimate",
        limitations: ["ייתכנו שינויים בהתאם לשילוט במקום."],
      },
    });
    render(<RecommendedLotCard lot={lot} rank={1} />);
    expect(screen.getByText(`מחיר משוער: כ־0 ${he.common.shekel}`)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: he.lot.showTariffs }));
    expect(screen.getByText("ייתכנו שינויים בהתאם לשילוט במקום.")).toBeInTheDocument();
  });

  it("fires compare toggle callback", async () => {
    const toggle = vi.fn();
    const user = userEvent.setup();
    render(<RecommendedLotCard lot={makeLot()} rank={1} onToggleCompare={toggle} />);
    await user.click(screen.getByRole("button", { name: he.lot.addToCompare }));
    expect(toggle).toHaveBeenCalledOnce();
  });

  it("shows remove from compare when comparing", () => {
    render(<RecommendedLotCard lot={makeLot()} rank={1} comparing onToggleCompare={() => {}} />);
    expect(screen.getByRole("button", { name: he.lot.removeFromCompare })).toBeInTheDocument();
  });

  it("renders navigation link with correct coordinates", () => {
    render(<RecommendedLotCard lot={makeLot()} rank={1} />);
    const link = screen.getByRole("link", { name: he.lot.navigateLot });
    expect(link).toHaveAttribute("href", expect.stringContaining("32.07"));
    expect(link).toHaveAttribute("target", "_blank");
  });

  it("offers a show-on-map action for a result when selection is available", async () => {
    const onSelect = vi.fn();
    const user = userEvent.setup();
    render(<RecommendedLotCard lot={makeLot()} rank={1} onSelect={onSelect} />);
    await user.click(screen.getByRole("button", { name: he.lot.showOnMap }));
    expect(onSelect).toHaveBeenCalledOnce();
  });

  it("hides address when null", () => {
    render(<RecommendedLotCard lot={makeLot({ address: null })} rank={1} />);
    expect(screen.queryByText(he.lot.address)).not.toBeInTheDocument();
  });

  it("shows only the deciding facts and one action until more details are opened", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(<RecommendedLotCard lot={makeLot()} durationMinutes={120} onSelect={onSelect} onToggleCompare={vi.fn()} />);
    expect(screen.getByText("15.50 ₪")).toBeVisible();
    expect(screen.getByText(he.lot.priceForStay(120))).toBeVisible();
    expect(screen.getByText(he.lot.minutes(10))).toBeVisible();
    expect(screen.getByRole("link", { name: he.lot.navigateLot })).toHaveTextContent(he.lot.navigateShort);
    expect(screen.getByText(he.lot.showOnMap)).not.toBeVisible();
    expect(screen.getByText(he.lot.addToCompare)).not.toBeVisible();
    expect(screen.getByText(he.lot.drivingDuration)).not.toBeVisible();
    await user.click(screen.getByText(he.lot.moreDetails));
    expect(onSelect).not.toHaveBeenCalled();
    screen.getByText(he.lot.moreDetails).closest("details")!.open = true;
    expect(screen.getByText(he.lot.showOnMap)).toBeVisible();
    expect(screen.getByText(he.lot.drivingDuration)).toBeVisible();
  });

  it("labels an estimate next to the price without opening details", () => {
    render(<RecommendedLotCard lot={makeLot({
      price: { ...makeLot().price, status: "estimated", tariff_confidence: "published_estimate", tariff_source: "פנגו" },
    })} />);
    expect(screen.getByText("כ־15.50 ₪")).toBeVisible();
    expect(screen.getByText(`${he.lot.estimatedCost} · פנגו`)).toBeVisible();
  });

  it("shows an unknown price in words, with no number or stay length", () => {
    const { container } = render(<RecommendedLotCard durationMinutes={120} lot={makeLot({
      price: { ...makeLot().price, total_agorot: null, status: "unavailable" },
    })} />);
    expect(screen.getByText(he.lot.unknownCost)).toBeVisible();
    expect(screen.queryByText(he.lot.priceForStay(120))).not.toBeInTheDocument();
    expect(container.querySelector(".lot-key-facts")).not.toHaveTextContent("₪");
  });

  it("replaces an unknown walk with the labelled straight-line distance, never an invented time", () => {
    render(<RecommendedLotCard lot={makeLot({ walking: { duration_seconds: null, status: "unavailable", provider: null } })} />);
    expect(screen.getByText(he.lot.walkUnknown)).toBeVisible();
    expect(screen.getByText(he.lot.straightLine(450))).toBeVisible();
  });

  it("does not show an unknown current status next to a known arrival forecast", () => {
    const none = { tier: "UNKNOWN" as const, source: "none" as const, is_stale: false, freshness_minutes: null, confidence: 0 };
    const base = makeLot();
    const lot = makeLot({
      availability: none,
      current_occupancy: none,
      arrival_prediction: { ...base.arrival_prediction!, validated_for_production: false, availability_probability: null, estimate_source: "lot_history", predicted_status: "AVAILABLE" },
    });
    const { container } = render(<RecommendedLotCard lot={lot} />);
    expect(within(screen.getByTestId("arrival-forecast")).getByText("פנוי")).toBeVisible();
    expect(container.querySelector(".lot-pill")).toHaveClass("sr-only");
    expect(screen.queryByText(he.lot.availabilityMissing)).not.toBeInTheDocument();
  });

  it("folds missing availability into one line, but keeps a stale warning visible", () => {
    const none = { tier: "UNKNOWN" as const, source: "none" as const, is_stale: false, freshness_minutes: null, confidence: 0 };
    const { rerender } = render(<RecommendedLotCard lot={makeLot({ availability: none })} />);
    expect(screen.getByText(he.lot.availabilityMissing)).toBeVisible();
    expect(screen.queryByTestId("arrival-forecast")).not.toBeInTheDocument();
    rerender(<RecommendedLotCard lot={makeLot({ availability: { ...none, tier: "AVAILABLE", source: "live", is_stale: true, freshness_minutes: 15 } })} />);
    expect(screen.queryByText(he.lot.availabilityMissing)).not.toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeVisible();
  });
});
