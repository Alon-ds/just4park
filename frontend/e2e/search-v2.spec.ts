import { expect, test } from "@playwright/test";
import { he } from "../src/i18n/he";

const lot = {
  lot_id: "e2e-lot", name: "E2E lot", lat: 32.08, lon: 34.79,
  address: null, parking_arrival_at: null, destination_arrival_at: null,
  driving: { duration_seconds: null, status: "unavailable", provider: null },
  walking: { duration_seconds: null, status: "unavailable", provider: null },
  price: { status: "unavailable", total_agorot: null, billed_hours: null,
    capped_by_daily_maximum: false, unavailable_reason: "Unverified tariff",
    tariff_source: null, tariff_source_url: null, tariff_verified_at: null,
    tariff_confidence: "unknown", tariff_observed_at: null,
    applied_tariff_rules: [], limitations: ["Unverified tariff"] },
  availability: { tier: "UNKNOWN", source: "none", is_stale: false,
    freshness_minutes: null, confidence: 0 },
  distance_m: 100,
  ranking: { score: 0.5, availability_score: 0.5, price_score: 0.5,
    drive_score: 0.5, walk_score: 0.5, distance_score: 0.5,
    reasons: [], missing: [], limitations: [] },
  arrival_prediction: {
    predicted_status: "UNKNOWN", target_arrival_at: null, issued_at: null,
    horizon_minutes: null, model_horizon_minutes: null, availability_probability: null,
    confidence: null, reliability: "insufficient_data", serving_mode: "unavailable",
    evidence_volume: 0, effective_sample_size: null, contributing_factors: [],
    model_version: null, source: null, limitations: [], unavailable_reason: "disabled",
    validated_for_production: false,
  },
};
const response = (name: string) => ({
  recommendations: [{ ...lot, name }], unknown_price_alternatives: [],
  total_candidates: 1, shortlisted: 1, routing_active: false,
  generated_at: new Date().toISOString(), constraint_messages: [], degradation_messages: [],
});

const forecastResponse = () => ({
  ...response("Zero chance fixture"),
  recommendations: [
    {
      ...lot,
      name: "Zero chance fixture",
      parking_arrival_at: "2026-12-08T02:00:00+02:00",
      destination_arrival_at: "2026-12-08T02:12:00+02:00",
      price: { status: "exact", total_agorot: 2000, billed_hours: 2,
        capped_by_daily_maximum: false, unavailable_reason: null,
        tariff_source: "Synthetic tariff", tariff_source_url: "https://example.test/tariff",
        tariff_verified_at: "2026-12-07T00:00:00Z", tariff_confidence: "verified",
        tariff_observed_at: "2026-12-06T00:00:00Z", applied_tariff_rules: ["Hourly"], limitations: [] },
      current_occupancy: { tier: "AVAILABLE", source: "live", observed_at: "2026-12-08T00:00:00Z", is_stale: true, freshness_minutes: 15, confidence: 1 },
      arrival_prediction: {
        predicted_status: "FULL", target_arrival_at: "2026-12-08T00:00:00Z",
        issued_at: "2026-12-07T22:00:00Z", horizon_minutes: 120, model_horizon_minutes: 120,
        availability_probability: 0, confidence: null, reliability: "insufficient_data",
        serving_mode: "synthetic", evidence_volume: 0, effective_sample_size: null,
        contributing_factors: [], model_version: "fixture-v1", source: "synthetic_fixture",
        limitations: ["synthetic fixture only"], unavailable_reason: null,
        validated_for_production: false,
      },
    },
    {
      ...lot,
      lot_id: "e2e-lot-b",
      name: "Other fixture",
      parking_arrival_at: "2026-12-08T02:10:00+02:00",
      destination_arrival_at: "2026-12-08T02:22:00+02:00",
      price: { status: "exact", total_agorot: 4000, billed_hours: 2,
        capped_by_daily_maximum: false, unavailable_reason: null,
        tariff_source: "Synthetic tariff", tariff_source_url: "https://example.test/tariff",
        tariff_verified_at: "2026-12-07T00:00:00Z", tariff_confidence: "verified",
        tariff_observed_at: "2026-12-06T00:00:00Z", applied_tariff_rules: ["Hourly"], limitations: [] },
      current_occupancy: { tier: "FULL", source: "live", observed_at: "2026-12-08T00:10:00Z", is_stale: false, freshness_minutes: 2, confidence: 1 },
      arrival_prediction: {
        predicted_status: "AVAILABLE", target_arrival_at: "2026-12-08T00:00:00Z",
        issued_at: "2026-12-07T22:00:00Z", horizon_minutes: 120, model_horizon_minutes: 120,
        availability_probability: 0.9, confidence: null, reliability: "insufficient_data",
        serving_mode: "synthetic", evidence_volume: 0, effective_sample_size: null,
        contributing_factors: [], model_version: "fixture-v1", source: "synthetic_fixture",
        limitations: ["synthetic fixture only"], unavailable_reason: null,
        validated_for_production: false,
      },
    },
    {
      ...lot,
      lot_id: "e2e-lot-c",
      name: "Unavailable forecast fixture",
      parking_arrival_at: "2026-12-08T02:20:00+02:00",
      price: { ...lot.price },
      current_occupancy: { tier: "UNKNOWN", source: "none", observed_at: null, is_stale: false, freshness_minutes: null, confidence: 0 },
      arrival_prediction: {
        ...lot.arrival_prediction,
        predicted_status: "UNKNOWN",
        availability_probability: null,
        serving_mode: "unavailable",
        unavailable_reason: "fixture unavailable",
      },
    },
  ],
});

test("Search V2 Hebrew autocomplete and stale-response protection", async ({ page }) => {
  let release!: () => void;
  const delayed = new Promise<void>((resolve) => { release = resolve; });
  let calls = 0;
  await page.route("**/api/users/auth/me", (route) => route.fulfill({
    json: { id: "e2e-user", email: "e2e@example.test", roles: ["driver"] },
  }));
  await page.route("**/api/users/v1/routines", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/marketplace/v1/listings/search**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/lots/v1/lots/search/v2", async (route) => {
    calls++;
    if (calls === 1) {
      await delayed;
      return route.fulfill({ json: response("Stale E2E lot") });
    }
    return route.fulfill({ json: response("Fresh E2E lot") });
  });
  await page.addInitScript(() => localStorage.setItem("j4p_token", "e2e-token"));
  await page.goto("/");
  const destination = page.getByPlaceholder(he.search.addressPlaceholder);
  await destination.fill("\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1");
  await expect(page.getByRole("option").first()).toBeVisible();
  await page.keyboard.press("Escape");
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("option").first()).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(destination).toHaveValue(/\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1/);

  const submit = page.locator("form button[type='submit']");
  await submit.click();
  await expect.poll(() => calls).toBe(1);
  await expect(submit).toBeDisabled();
  await page.getByLabel(he.search.radius).fill("1500");
  await expect(submit).toBeEnabled();
  await submit.click();
  await expect(page.getByTestId("recommended-lot-card")).toContainText("Fresh E2E lot");
  const staleResponse = page.waitForResponse((r) =>
    r.url().endsWith("/v1/lots/search/v2") && r.request().postDataJSON().max_total_agorot === null
  );
  release();
  await staleResponse;
  await expect(page.getByTestId("recommended-lot-card")).toContainText("Fresh E2E lot");
  await expect(page.getByText("Stale E2E lot")).toHaveCount(0);
  await expect.poll(() => page.locator("body").evaluate((node) => getComputedStyle(node).direction)).toBe("rtl");
});

test("renders Search V2 status-shaped occupancy and incomplete optional fields safely", async ({ page }) => {
  await page.route("**/api/users/auth/me", (route) => route.fulfill({
    json: { id: "e2e-user", email: "e2e@example.test", roles: ["driver"] },
  }));
  await page.route("**/api/users/v1/routines", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/marketplace/v1/listings/search**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/lots/v1/lots/search/v2", (route) => route.fulfill({ json: {
    recommendations: [{
      ...lot,
      price: { ...lot.price, total_agorot: 0, status: "exact", tariff_confidence: "verified",
        limitations: null, applied_tariff_rules: null },
      current_occupancy: { status: "AVAILABLE", source: "live", observed_at: null,
        is_stale: false, freshness_minutes: null, confidence: 1 },
      arrival_prediction: null,
      ranking: { ...lot.ranking, reasons: null, missing: null, limitations: null },
    }, {
      ...lot,
      lot_id: "e2e-lot-2",
      name: "Second E2E lot",
      lat: 32.081,
      lon: 34.791,
      current_occupancy: { status: "FULL", source: "live", observed_at: null,
        is_stale: false, freshness_minutes: null, confidence: 1 },
      arrival_prediction: undefined,
      ranking: { ...lot.ranking, reasons: null, missing: null, limitations: null },
    }],
    total_candidates: 2, shortlisted: 2, routing_active: false,
    generated_at: new Date().toISOString(),
  } }));
  await page.addInitScript(() => localStorage.setItem("j4p_token", "e2e-token"));
  await page.goto("/");
  const destination = page.getByPlaceholder(he.search.addressPlaceholder);
  await destination.fill("איכילוב");
  await page.getByRole("option").first().click();
  await page.locator("form button[type='submit']").click();

  const card = page.getByTestId("recommended-lot-card");
  await expect(card).toHaveCount(2);
  await expect(card.nth(0)).toContainText("E2E lot");
  // Current occupancy and arrival forecast are intentionally separate. The
  // customer contract uses the concise categorical label "פנוי".
  await expect(card.nth(0)).toContainText(he.status.AVAILABLE);
  await expect(card.nth(0)).toContainText(he.lot.predictionUnavailable);
  await expect(card.nth(0)).toContainText(he.lot.freeCost);
  await expect(card.nth(1)).toContainText("כמעט מלא");
  await expect(page.locator(".maplibre-parking-pin, .leaflet-marker-icon, .maplibre-price-marker")).toHaveCount(2);
  await page.getByRole("button", { name: he.lot.addToCompare }).nth(0).click();
  await page.getByRole("button", { name: he.lot.addToCompare }).nth(0).click();
  const compare = page.locator(".compare-panel");
  await expect(compare).toContainText(he.lot.currentOccupancy);
  await expect(compare).toContainText(he.status.AVAILABLE);
  await expect(compare).toContainText("כמעט מלא");
  await expect(page.getByRole("alert").filter({ hasText: he.common.genericError })).toHaveCount(0);
});

test("reset filters restores default search criteria and searches again while preserving destination", async ({ page }) => {
  // On mobile the radius filter is hidden and reset lives in the mobile filter sheet, so this flow
  // verifies the reset on the mobile layout where the control exists.
  await page.setViewportSize({ width: 390, height: 844 });
  const searchBodies: Record<string, unknown>[] = [];
  await page.route("**/api/users/auth/me", (route) => route.fulfill({
    json: { id: "e2e-user", email: "e2e@example.test", roles: ["driver"] },
  }));
  await page.route("**/api/users/v1/routines", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/marketplace/v1/listings/search**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/lots/v1/lots/search/v2", (route) => {
    searchBodies.push(route.request().postDataJSON());
    return route.fulfill({ json: response("Reset fixture") });
  });
  await page.addInitScript(() => localStorage.setItem("j4p_token", "e2e-token"));
  await page.goto("/");
  // The mobile layout opens the destination field from a trigger; the input itself is hidden until then.
  await page.locator(".mobile-destination-trigger").click();
  const destination = page.locator(".search-form input").first();
  await destination.fill("איכילוב");
  await expect(page.getByRole("option").first()).toBeVisible();
  await page.getByRole("option").first().click();
  await expect(page.locator(".mobile-driver-actions button").nth(1)).toBeEnabled();
  await page.locator(".mobile-driver-actions button").nth(1).click();
  await expect.poll(() => searchBodies.length).toBe(1);
  await expect(page.getByTestId("recommended-lot-card")).toBeVisible();
  expect(searchBodies[0].max_total_agorot).toBeNull();
  expect(searchBodies[0].max_walking_distance_m).toBeNull();

  await page.locator("summary", { hasText: "סינון מתקדם" }).click();
  await page.getByRole("button", { name: he.search.resetFilters }).click();
  await expect.poll(() => searchBodies.length).toBe(2);
  await expect(page.getByTestId("recommended-lot-card")).toBeVisible();
  expect(searchBodies[1].max_total_agorot).toBeNull();
  expect(searchBodies[1].max_walking_distance_m).toBeNull();
  expect(searchBodies[1].radius_m).toBe(800);
  expect(destination).toHaveValue(/איכילוב/);
});

test("walking route action renders the provider geometry on the map", async ({ page }) => {
  await page.route("**/api/users/auth/me", (route) => route.fulfill({
    json: { id: "e2e-user", email: "e2e@example.test", roles: ["driver"] },
  }));
  await page.route("**/api/users/v1/routines", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/marketplace/v1/listings/search**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/lots/v1/lots/search/v2", (route) => route.fulfill({
    json: {
      ...response("Walkable fixture"),
      recommendations: [{
        ...lot,
        walking: {
          duration_seconds: 480, status: "exact", provider: "amazon_location_routes_v2",
          distance_meters: 640, calculated_at: new Date().toISOString(),
          geometry: [{ lat: 32.08, lon: 34.79 }, { lat: 32.081, lon: 34.791 }, { lat: 32.082, lon: 34.792 }],
        },
      }],
    },
  }));
  await page.addInitScript(() => localStorage.setItem("j4p_token", "e2e-token"));
  await page.goto("/");
  const destination = page.getByPlaceholder(he.search.addressPlaceholder);
  await destination.fill("איכילוב");
  await page.getByRole("option").first().click();
  await page.locator("form button[type='submit']").click();
  const card = page.getByTestId("recommended-lot-card");
  await expect(card).toContainText("640");
  await expect(card).toContainText(he.lot.walkingDistance);
  await card.getByRole("button", { name: he.lot.walkingRoute }).click();
  // MapLibre draws the route in its canvas layer, so the rendered route count is the observable signal.
  await expect(page.locator("[data-map-engine='maplibre']")).toHaveAttribute("data-route-count", "1");
});

test("Search V2 keeps current occupancy separate and compares semantic forecast labels", async ({ page }, testInfo) => {
  await page.route("**/api/users/auth/me", (route) => route.fulfill({
    json: { id: "e2e-user", email: "e2e@example.test", roles: ["driver"] },
  }));
  await page.route("**/api/users/v1/routines", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/marketplace/v1/listings/search**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/lots/v1/lots/search/v2", (route) => route.fulfill({ json: forecastResponse() }));
  await page.addInitScript(() => localStorage.setItem("j4p_token", "e2e-token"));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: he.search.title })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("sprint04-fixture-search-controls.png"), fullPage: true });
  const destination = page.getByPlaceholder(he.search.addressPlaceholder);
  await destination.fill("\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1");
  await page.getByRole("option").first().click();
  await page.locator("form button[type='submit']").click();

  const cards = page.getByTestId("recommended-lot-card");
  await expect(cards).toHaveCount(3);
  await expect(cards.first()).toContainText(he.lot.predictionUnavailable);
  await expect(cards.first()).not.toContainText(/\d+%/);
  await expect(cards.first()).not.toContainText(he.lot.syntheticPrediction);
  await expect(cards.first()).toContainText(`${he.lot.currentOccupancy}: ${he.lot.currentStatusUnknown}`);
  await expect(cards.first()).not.toContainText(`${he.lot.currentOccupancy}: ${he.lot.availableNow}`);
  await expect(cards.first().getByTestId("current-occupancy")).toContainText(he.lot.stale);
  await expect(cards.first()).toContainText(he.lot.parkingDuration);
  await expect(cards.first()).toContainText(he.lot.parkingExit);
  await expect(cards.first()).toContainText("20.00");
  await expect(cards.first().getByTestId("forecast-availability-scale")).toHaveCount(0);
  await expect(cards.nth(1)).toContainText(he.lot.predictionUnavailable);
  await expect(cards.nth(2)).toContainText(he.lot.predictionUnavailable);
  await expect(cards.nth(2)).toContainText(he.lot.unknownCost);
  await page.screenshot({ path: testInfo.outputPath("sprint04-fixture-result-cards-current-occupancy.png"), fullPage: true });
  await page.screenshot({ path: testInfo.outputPath("sprint04-fixture-missing-forecast.png"), fullPage: true });
  for (const width of [360, 390, 430, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.screenshot({ path: testInfo.outputPath(`v2.1-search-results-${width}.png`), fullPage: true });
  }
  await expect(cards.first().getByRole("link", { name: he.lot.navigateLot })).toHaveAttribute(
    "href", /destination=32\.08,34\.79/,
  );
  await cards.nth(1).getByRole("button", { name: he.lot.showOnMap }).click();
  await cards.nth(0).getByRole("button", { name: he.lot.addToCompare }).click();
  await cards.nth(1).getByRole("button", { name: he.lot.addToCompare }).click();
  await cards.nth(2).getByRole("button", { name: he.lot.addToCompare }).click();
  const comparison = page.getByRole("region", { name: he.lot.compareSelected });
  await expect(comparison.locator("thead th")).toHaveCount(4);
  await expect(comparison).toContainText(he.lot.predictionUnavailable);
  await expect(comparison).not.toContainText(/\d+%/);
  await expect(comparison).toContainText(he.lot.currentStatusUnknown);
  await expect(comparison).toContainText("כמעט מלא");
  await expect(comparison).toContainText("20.00");
  await expect(comparison).toContainText("40.00");
  await expect(comparison).toContainText(he.lot.predictionUnavailable);
  await expect(comparison).toContainText(he.lot.unknownCost);
  await page.screenshot({ path: testInfo.outputPath("sprint04-fixture-three-lot-comparison.png"), fullPage: true });
  await cards.first().getByRole("button", { name: he.lot.removeFromCompare }).click();
  await expect(comparison.locator("thead th")).toHaveCount(3);
  await cards.first().getByRole("button", { name: he.lot.addToCompare }).click();
  await expect(comparison.locator("thead th")).toHaveCount(4);
  await comparison.getByRole("button", { name: he.lot.clearCompare }).click();
  await expect(page.getByRole("region", { name: he.lot.compareSelected })).toHaveCount(0);
  await cards.first().getByRole("button", { name: he.lot.showTariffs }).click();
  await expect(cards.first().getByRole("note")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("sprint04-fixture-tariff-breakdown.png"), fullPage: true });
});
