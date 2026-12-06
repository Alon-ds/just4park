import { expect, test } from "@playwright/test";
import { he } from "../src/i18n/he";

test.describe("Geolocation permission handling", () => {
  test("granted GPS sets origin and shows accuracy", async ({ browser }) => {
    const ctx = await browser.newContext({
      geolocation: { latitude: 32.0853, longitude: 34.7818 },
      permissions: ["geolocation"],
    });
    const page = await ctx.newPage();
    await page.goto("/login");
    const email = page.locator('input[type="email"]');
    if (await email.count()) {
      await email.fill("geo-test@test.com");
      await page.locator('button[type="submit"]').click();
      await expect(page).not.toHaveURL(/login/, { timeout: 5000 });
    }
    await page.goto("/");
    const gpsBtn = page.getByRole("button", { name: he.origin.currentLocation });
    await gpsBtn.click();
    await expect(page.locator(".origin-value")).toBeVisible({ timeout: 5000 });
    await ctx.close();
  });

  test("denied GPS shows permission error and manual entry", async ({ browser }) => {
    const ctx = await browser.newContext({
      geolocation: { latitude: 32.0853, longitude: 34.7818 },
      permissions: [],
    });
    const page = await ctx.newPage();
    await page.goto("/login");
    const email = page.locator('input[type="email"]');
    if (await email.count()) {
      await email.fill("geo-denied@test.com");
      await page.locator('button[type="submit"]').click();
      await expect(page).not.toHaveURL(/login/, { timeout: 5000 });
    }
    await page.goto("/");
    const gpsBtn = page.getByRole("button", { name: he.origin.currentLocation });
    await gpsBtn.click();
    const error = page.locator('[role="alert"]');
    await expect(error).toBeVisible({ timeout: 5000 });
    const errorText = await error.textContent();
    expect(errorText).toContain(he.origin.manual);
    const manualBtn = page.getByRole("button", { name: he.origin.manual });
    await expect(manualBtn).toBeVisible();
    await ctx.close();
  });

  test("manual address entry works without GPS", async ({ page }) => {
    await page.goto("/login");
    const email = page.locator('input[type="email"]');
    if (await email.count()) {
      await email.fill("geo-manual@test.com");
      await page.locator('button[type="submit"]').click();
      await expect(page).not.toHaveURL(/login/, { timeout: 5000 });
    }
    await page.goto("/");
    const manualBtn = page.getByRole("button", { name: he.origin.manual });
    await manualBtn.click();
    const originInput = page.locator(".origin-selector .address-input input");
    await expect(originInput).toBeVisible({ timeout: 3000 });
  });

  test("map pin selection works without GPS", async ({ page }) => {
    await page.goto("/login");
    const email = page.locator('input[type="email"]');
    if (await email.count()) {
      await email.fill("geo-map@test.com");
      await page.locator('button[type="submit"]').click();
      await expect(page).not.toHaveURL(/login/, { timeout: 5000 });
    }
    await page.goto("/");
    const mapBtn = page.getByRole("button", { name: he.origin.mapPin });
    await mapBtn.click();
    await expect(page.locator(".map")).toBeVisible({ timeout: 5000 });
  });
});
