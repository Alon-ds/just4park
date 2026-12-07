import { expect, test } from "@playwright/test";

/**
 * Search E2E tests.
 *
 * GPS is denied by default in Playwright; tests verify graceful fallback.
 * No real prices, coordinates or availability are fabricated.
 */

test.use({
  permissions: [], // GPS denied
  geolocation: undefined,
});

// Search page requires authentication. These tests verify auth redirect behaviour.
// Full search journey tests (GPS, form submission) require a logged-in fixture
// and backend services — add via test.use({ storageState }) once auth fixtures exist.

test.describe("Search — auth required", () => {
  test("/ redirects to login when not authenticated", async ({ page }) => {
    await page.goto("/");
    await expect(page).toHaveURL(/login/);
  });
});
