import { expect, test } from "@playwright/test";

const lot = {
  id: "e2e-lot",
  name: "E2E lot",
  lat: 32.08,
  lon: 34.79,
  city: "tel_aviv",
  status: "AVAILABLE",
  source: "live",
  freshness_minutes: 1,
  is_stale: false,
  confidence: 1,
  distance_m: 100,
  score: 1,
  tariff_day: null,
  tariff_night: null,
};

test("Search V2 Hebrew autocomplete and stale-response protection", async ({ page }) => {
  let resolveSearch: (() => void) | undefined;
  await page.route("**/auth/me", (route) => route.fulfill({ json: { id: "e2e-user", email: "e2e@example.test", roles: ["driver"] } }));
  await page.route("**/v1/routines", (route) => route.fulfill({ json: [] }));
  await page.route("**/listings/search**", (route) => route.fulfill({ json: [] }));
  await page.route("**/lots/search**", async (route) => {
    await new Promise<void>((resolve) => { resolveSearch = resolve; });
    await route.fulfill({ json: { lots: [lot], partial_error: null } });
  });
  await page.addInitScript(() => localStorage.setItem("j4p_token", "e2e-token"));
  await page.goto("/");

  const destination = page.getByPlaceholder(/\u05db\u05ea\u05d5\u05d1\u05ea/);
  await destination.fill("\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1");
  await expect(page.getByRole("option").first()).toBeVisible();
  await page.keyboard.press("Escape");
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("option").first()).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(destination).toHaveValue(/\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1/);

  await page.getByRole("button", { name: /\u05d7\u05e4\u05e9/ }).click();
  await expect(page.getByRole("button", { name: /\u05de\u05d7\u05e4\u05e9/ })).toBeDisabled();
  const exit = page.getByLabel(/\u05e2\u05d6\u05d9\u05d1\u05d4/);
  await exit.fill("2026-12-02T19:00");
  resolveSearch?.();
  await expect(page.getByText("E2E lot")).not.toBeVisible();
  await expect.poll(() => page.locator("body").evaluate((node) => getComputedStyle(node).direction)).toBe("rtl");
});
