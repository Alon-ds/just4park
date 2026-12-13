import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { LotComparePanel } from "./LotComparePanel";

const baseLot: RecommendedLot = {
  lot_id: "lot1",
  name: "Lot A",
  lat: 32.07,
  lon: 34.77,
  address: "Street 1",
  distance_m: 500,
  availability: { tier: "AVAILABLE", is_stale: false, freshness_minutes: 2, source: "live", confidence: 0.95 },
  driving: { status: "exact", duration_seconds: 300, provider: null },
  walking: { status: "exact", duration_seconds: 600, provider: null },
  price: {
    status: "exact",
    total_agorot: 1500,
    billed_hours: null,
    capped_by_daily_maximum: false,
    unavailable_reason: null,
    tariff_source: "Operator sheet",
    tariff_source_url: null,
    tariff_verified_at: "2026-12-07T00:00:00Z",
    tariff_confidence: "verified",
    tariff_observed_at: "2026-12-06T00:00:00Z",
    applied_tariff_rules: [],
    limitations: [],
  },
  parking_arrival_at: "2026-12-03T10:00:00Z",
  destination_arrival_at: "2026-12-03T10:10:00Z",
  ranking: { score: 90, availability_score: 25, price_score: 25, drive_score: 20, walk_score: 10, distance_score: 10, reasons: [], missing: [], limitations: [] },
};

const lot2: RecommendedLot = {
  ...baseLot,
  lot_id: "lot2",
  name: "Lot B",
  distance_m: 800,
  price: { ...baseLot.price, total_agorot: 2000 },
};

describe("LotComparePanel", () => {
  it("returns null with fewer than 2 lots", () => {
    const { container } = render(<LotComparePanel lots={[baseLot]} onClose={vi.fn()} />);
    expect(container.innerHTML).toBe("");
  });

  it("renders comparison table with lot names and metrics", () => {
    render(<LotComparePanel lots={[baseLot, lot2]} onClose={vi.fn()} />);
    expect(screen.getByText("Lot A")).toBeInTheDocument();
    expect(screen.getByText("Lot B")).toBeInTheDocument();
    expect(screen.getByText(he.lot.drivingDuration)).toBeInTheDocument();
    expect(screen.getByText(he.lot.totalCost)).toBeInTheDocument();
    expect(screen.getAllByRole("row")).toHaveLength(6);
    expect(screen.queryByText(he.lot.tariffSource)).not.toBeInTheDocument();
    expect(screen.queryByText(he.lot.tariffConfidenceLabel)).not.toBeInTheDocument();
  });

  it("uses the same published estimate wording as the result card", () => {
    const estimated = {
      ...baseLot,
      price: {
        ...baseLot.price,
        status: "estimated" as const,
        total_agorot: 4800,
        tariff_confidence: "published_estimate" as const,
      },
    };
    render(<LotComparePanel lots={[estimated, lot2]} onClose={vi.fn()} />);
    expect(screen.getByText(`מחיר משוער: כ־48.00 ${he.common.shekel}`)).toBeInTheDocument();
  });

  it("shows unavailable when prediction probability is missing", () => {
    render(<LotComparePanel lots={[baseLot, lot2]} onClose={vi.fn()} />);
    const forecastRow = screen.getAllByRole("row").find((row) =>
      row.textContent?.includes(he.lot.futureAvailability),
    );
    expect(forecastRow?.textContent).toContain(he.lot.predictionUnavailable);
    expect(screen.queryByText(/NaN%/)).not.toBeInTheDocument();
  });

  it("uses the lot card fallback status when a non-production estimate has no probability", () => {
    const prediction = {
      predicted_status: "AVAILABLE" as const,
      target_arrival_at: "2026-12-08T00:00:00Z",
      issued_at: "2026-12-07T22:00:00Z",
      horizon_minutes: 120,
      model_horizon_minutes: 120,
      availability_probability: null,
      confidence: null,
      reliability: "low" as const,
      serving_mode: "shadow" as const,
      evidence_volume: 0,
      effective_sample_size: 0,
      contributing_factors: [],
      model_version: "fixture-v1",
      source: "fallback",
      estimate_source: "current_persistence" as const,
      limitations: [],
      unavailable_reason: null,
      validated_for_production: false,
    };
    render(<LotComparePanel lots={[{ ...baseLot, arrival_prediction: prediction }, lot2]} onClose={vi.fn()} />);
    const forecastRow = screen.getAllByRole("row").find((row) => row.textContent?.includes(he.lot.futureAvailability));
    const cells = forecastRow ? Array.from(forecastRow.querySelectorAll("td")) : [];
    expect(cells[1]?.textContent).toBe("פנוי");
    expect(cells[1]?.textContent).not.toContain(he.lot.predictionUnavailable);
  });

  it("compares current occupancy and freshness separately from forecast", () => {
    const prediction = {
      predicted_status: "AVAILABLE" as const,
      target_arrival_at: "2026-12-08T00:00:00Z",
      issued_at: "2026-12-07T22:00:00Z",
      horizon_minutes: 120,
      model_horizon_minutes: 120,
      availability_probability: 0.95,
      confidence: null,
      reliability: "medium" as const,
      serving_mode: "production" as const,
      evidence_volume: 20,
      effective_sample_size: 10,
      contributing_factors: [],
      model_version: "model-v1",
      source: "validated",
      limitations: [],
      unavailable_reason: null,
      validated_for_production: true,
    };
    const current = {
      tier: "FULL" as const,
      source: "live" as const,
      observed_at: "2026-12-08T08:30:00Z",
      is_stale: true,
      freshness_minutes: 20,
      confidence: 1,
    };
    render(<LotComparePanel lots={[
      { ...baseLot, arrival_prediction: prediction, current_occupancy: current },
      { ...lot2, arrival_prediction: prediction, current_occupancy: current },
    ]} onClose={vi.fn()} />);

    const forecastRow = screen.getAllByRole("row").find((row) =>
      row.textContent?.includes(he.lot.futureAvailability),
    );
    const currentRow = screen.getAllByRole("row").find((row) =>
      row.textContent?.includes(he.lot.currentOccupancy),
    );
    expect(forecastRow?.textContent).toContain(he.lot.highAvailability);
    expect(currentRow?.textContent).toContain(he.lot.currentStatusUnknown);
    expect(screen.queryByText(he.lot.currentOccupancyFreshness)).not.toBeInTheDocument();
    expect(forecastRow?.textContent).not.toMatch(/\d+%/);
  });

  it("compares availability probability separately from model confidence", () => {
    const prediction = {
      predicted_status: "LIMITED" as const,
      target_arrival_at: "2026-12-08T00:00:00Z",
      issued_at: "2026-12-07T22:00:00Z",
      horizon_minutes: 120,
      model_horizon_minutes: 120,
      availability_probability: 0,
      confidence: 0.4,
      reliability: "low" as const,
      serving_mode: "production" as const,
      evidence_volume: 12,
      effective_sample_size: 8.5,
      contributing_factors: [],
      model_version: "fixture-v2",
      source: "fixture",
      limitations: ["test only"],
      unavailable_reason: null,
      validated_for_production: true,
    };
    render(<LotComparePanel lots={[
      { ...baseLot, arrival_prediction: prediction },
      { ...lot2, arrival_prediction: prediction },
    ]} onClose={vi.fn()} />);
    const forecastRow = screen.getAllByRole("row").find((row) =>
      row.textContent?.includes(he.lot.futureAvailability),
    );
    expect(forecastRow?.textContent).toContain(he.lot.predictedFull);
    expect(forecastRow?.textContent).not.toMatch(/\d+%/);
    expect(screen.queryByText(he.lot.forecastReliability)).not.toBeInTheDocument();
    expect(screen.queryByText("fixture-v2")).not.toBeInTheDocument();
  });

  it.each([
    [0, he.lot.predictedFull],
    [0.1, he.lot.lowAvailability],
    [0.25, he.lot.lowAvailability],
    [0.5, he.lot.mediumAvailability],
    [0.75, he.lot.highAvailability],
    [1, he.lot.highAvailability],
  ])("compares a %s future probability using a semantic label", (probability, label) => {
    const prediction = {
      predicted_status: "AVAILABLE" as const,
      target_arrival_at: "2026-12-08T00:00:00Z",
      issued_at: "2026-12-07T22:00:00Z",
      horizon_minutes: 120,
      model_horizon_minutes: 120,
      availability_probability: probability,
      confidence: 0.35,
      reliability: "medium" as const,
      serving_mode: "production" as const,
      evidence_volume: 10,
      effective_sample_size: 5,
      contributing_factors: [],
      model_version: "fixture-v1",
      source: "synthetic_fixture",
      limitations: [],
      unavailable_reason: null,
      validated_for_production: true,
    };
    render(<LotComparePanel lots={[
      { ...baseLot, arrival_prediction: prediction },
      { ...lot2, arrival_prediction: prediction },
    ]} onClose={vi.fn()} />);

    const forecastRow = screen.getAllByRole("row").find((row) =>
      row.textContent?.includes(he.lot.futureAvailability),
    );
    expect(forecastRow?.textContent).toContain(label);
    expect(forecastRow?.textContent).not.toMatch(/\d+%/);
    expect(screen.queryByText(he.lot.forecastReliability)).not.toBeInTheDocument();
  });

  it("calls onClose when clear button is clicked", async () => {
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<LotComparePanel lots={[baseLot, lot2]} onClose={onClose} />);
    await user.click(screen.getByRole("button", { name: he.lot.clearCompare }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
