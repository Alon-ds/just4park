import { expect, test } from "@playwright/test";
import { he } from "../src/i18n/he";

const lot = {
  lot_id: "e2e-lot", name: "E2E lot", lat: 32.08, lon: 34.79,
  address: null, parking_arrival_at: null, destination_arrival_at: null,
  driving: { duration_seconds: null, status: "unavailable", provider: null },
  walking: { duration_seconds: null, status: "unavailable", provider: null },
  price: { status: "unavailable", total_agorot: null, billed_hours: null,
    capped_by_daily_maximum: false, unavailable_reason: "Unverified tariff" },
  availability: { tier: "UNKNOWN", source: "none", is_stale: false,
    freshness_minutes: null, confidence: 0 },
  distance_m: 100,
  ranking: { score: 0.5, availability_score: 0.5, price_score: 0.5,
    drive_score: 0.5, walk_score: 0.5, distance_score: 0.5,
    reasons: [], missing: [], limitations: [] },
};
const response = (name: string) => ({
  recommendations: [{ ...lot, name }], unknown_price_alternatives: [],
  total_candidates: 1, shortlisted: 1, routing_active: false,
  generated_at: new Date().toISOString(), constraint_messages: [], degradation_messages: [],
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

  const submit = page.getByRole("button", { name: he.search.submit, exact: true });
  await submit.click();
  await expect.poll(() => calls).toBe(1);
  await expect(submit).toBeDisabled();
  await page.getByRole("spinbutton", { name: he.search.maxPrice }).fill("20");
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
