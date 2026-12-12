import { expect, test } from "@playwright/test";

test.describe("active MapLibre renderer", () => {
  test("renders the vector map and supports 2D/3D control", async ({ page }, testInfo) => {
    test.setTimeout(120_000);
    await page.route("**/api/users/auth/me", (route) => route.fulfill({ json: { id: "map-user", email: "map@example.test", roles: ["driver"] } }));
    await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [] }));
    await page.addInitScript(() => localStorage.setItem("j4p_token", "maplibre-test-token"));
    await page.goto("/");
    const map = page.locator('[data-map-engine="maplibre"]');
    await expect(map).toBeVisible();
    await expect(map).toHaveAttribute("data-map-ready", "ready", { timeout: 30_000 });
    await expect.poll(async () => await map.getAttribute("data-map-style"), { timeout: 30_000 }).toBe("just4park monochrome overlay");
    await expect(page.locator(".maplibre-price-marker")).toHaveCount(0);
    const toggle = page.locator(".maplibre-3d-toggle");
    await expect(toggle).toBeVisible();
    await toggle.evaluate((element) => (element as HTMLButtonElement).click());
    await expect(toggle).toHaveText("2D");
    await page.screenshot({ path: testInfo.outputPath("v3.3-maplibre-3d-390.png"), fullPage: true });
    await toggle.evaluate((element) => (element as HTMLButtonElement).click());
    await expect(toggle).toHaveText("3D");
    for (const width of [360, 390, 430, 768, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.screenshot({ path: testInfo.outputPath(`v3.2-maplibre-${width}.png`), fullPage: true });
    }
  });
});
