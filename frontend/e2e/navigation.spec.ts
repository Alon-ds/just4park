import { expect, test } from "@playwright/test";

/**
 * Navigation and page structure E2E tests.
 *
 * Verifies that all protected routes redirect to login,
 * and that the login page has the expected structure.
 */

const PROTECTED_ROUTES = [
  "/",
  "/bookings",
  "/routines",
  "/host",
  "/host/camera",
  "/chat",
  "/appeals",
  "/profile",
  "/book",
];

test.describe("Protected route gating", () => {
  for (const route of PROTECTED_ROUTES) {
    test(`${route} redirects to login`, async ({ page }) => {
      await page.goto(route);
      await expect(page).toHaveURL(/login/);
    });
  }
});

test.describe("Login page structure", () => {
  test("has heading and login button", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("button")).toBeVisible();
  });

  test("no console errors on login page", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));
    await page.goto("/login");
    await page.waitForLoadState("networkidle");
    expect(errors).toHaveLength(0);
  });
});
