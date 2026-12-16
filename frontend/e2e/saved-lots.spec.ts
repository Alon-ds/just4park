import { expect, test, type Page } from "@playwright/test";
import { he } from "../src/i18n/he";
import { PLACES } from "../src/lib/places";

const lot = {
  lot_id: "fav-e2e-lot", name: "Favorite E2E lot", lat: 32.08, lon: 34.79,
  address: "Example Street 1", parking_arrival_at: null, destination_arrival_at: null,
  driving: { duration_seconds: null, status: "unavailable", provider: null },
  walking: { duration_seconds: null, status: "unavailable", provider: null },
  price: { status: "unavailable", total_agorot: null, billed_hours: null,
    capped_by_daily_maximum: false, unavailable_reason: "Unverified tariff",
    tariff_source: null, tariff_source_url: null, tariff_verified_at: null,
    tariff_confidence: "unknown", tariff_observed_at: null,
    applied_tariff_rules: [], limitations: ["Unverified tariff"] },
  availability: { tier: "UNKNOWN", source: "none", is_stale: false, freshness_minutes: null, confidence: 0 },
  distance_m: 100,
  ranking: { score: 0.5, availability_score: 0.5, price_score: 0.5, drive_score: 0.5,
    walk_score: 0.5, distance_score: 0.5, reasons: [], missing: [], limitations: [] },
};

/** A tiny in-memory stand-in for the saved-lots service, so saves survive a page reload. */
async function mockApp(page: Page, options: { failSave?: boolean } = {}) {
  const saved = new Map<string, { saved_at: string }>();
  const row = (id: string) => ({
    lot_id: id, name: lot.name, lat: lot.lat, lon: lot.lon, address: lot.address,
    city: "tel_aviv", saved_at: saved.get(id)?.saved_at ?? new Date().toISOString(),
  });
  await page.route("**/api/users/auth/me", (route) => route.fulfill({
    json: { id: "e2e-user", email: "e2e@example.test", roles: ["driver"] },
  }));
  await page.route("**/api/users/v1/routines", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/marketplace/v1/listings/search**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/lots/v1/lots/search/v2", (route) => route.fulfill({ json: {
    recommendations: [lot], unknown_price_alternatives: [], total_candidates: 1, shortlisted: 1,
    routing_active: false, generated_at: new Date().toISOString(), constraint_messages: [], degradation_messages: [],
  } }));
  await page.route("**/api/users/v1/saved-lots", (route) =>
    route.fulfill({ json: [...saved.keys()].map(row) }));
  await page.route("**/api/users/v1/saved-lots/*", (route) => {
    const id = decodeURIComponent(new URL(route.request().url()).pathname.split("/").pop() ?? "");
    if (route.request().method() === "PUT") {
      if (options.failSave) return route.fulfill({ status: 500, json: { error: { code: "INTERNAL", message: "x" } } });
      saved.set(id, { saved_at: new Date().toISOString() });
      return route.fulfill({ json: row(id) });
    }
    saved.delete(id);
    return route.fulfill({ status: 204, body: "" });
  });
  await page.addInitScript(() => localStorage.setItem("j4p_token", "e2e-token"));
  return saved;
}

async function searchNearSarona(page: Page) {
  await page.goto("/");
  const sarona = PLACES.find((place) => place.id === "sarona")!;
  await page.getByPlaceholder(he.search.addressPlaceholder).fill(sarona.name);
  await page.getByRole("option").first().click();
  await page.getByRole("button", { name: he.search.submit }).click();
  await expect(page.getByTestId("recommended-lot-card")).toBeVisible();
}

test("saving a result keeps it across a reload and lists it on the favorites page", async ({ page }) => {
  const saved = await mockApp(page);
  await searchNearSarona(page);

  await page.getByRole("button", { name: he.lot.saveFavorite }).click();
  await expect(page.getByRole("button", { name: he.lot.removeFavorite })).toHaveAttribute("aria-pressed", "true");
  expect([...saved.keys()]).toEqual(["fav-e2e-lot"]);

  // A fresh page load shows the lot as already saved.
  await searchNearSarona(page);
  await expect(page.getByRole("button", { name: he.lot.removeFavorite })).toBeVisible();

  await page.getByRole("link", { name: he.nav.savedLots }).first().click();
  await expect(page).toHaveURL(/\/saved-lots$/);
  await expect(page.getByRole("heading", { name: he.favorites.title })).toBeVisible();
  await expect(page.getByTestId("saved-lot")).toContainText("Favorite E2E lot");

  await page.getByRole("button", { name: he.lot.removeFavorite }).click();
  await expect(page.getByText(he.favorites.empty)).toBeVisible();
  expect(saved.size).toBe(0);
});

test("a failed save puts the button back and says so", async ({ page }) => {
  const saved = await mockApp(page, { failSave: true });
  await searchNearSarona(page);

  await page.getByRole("button", { name: he.lot.saveFavorite }).click();

  await expect(page.getByText(he.favorites.saveFailed)).toBeVisible();
  await expect(page.getByRole("button", { name: he.lot.saveFavorite })).toHaveAttribute("aria-pressed", "false");
  expect(saved.size).toBe(0);
});
