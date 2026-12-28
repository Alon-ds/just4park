import { expect, test } from "@playwright/test";
import { he } from "../src/i18n/he";
import { PLACES } from "../src/lib/places";

// Opt-in: runs the favorites flow in a real browser against a running backend (no mocks).
//   E2E_REAL_BACKEND=1 npx playwright test e2e/saved-lots-real.spec.ts
// The dev server must proxy to the services (ENV=dev for dev-login), and the database needs a public
// lot named "Sarona lot" near the Sarona place, with a user who has no saved lots.
test.skip(!process.env.E2E_REAL_BACKEND, "needs a running backend with seeded lots");

test("saves a real lot, keeps it after a reload, lists it and removes it", async ({ page }) => {
  const email = `driver-${Date.now()}@just4park.test`;
  await page.goto("/login");
  await page.getByLabel(he.login.devEmail).fill(email);
  await page.getByRole("button", { name: he.login.devSubmit }).click();
  await expect(page.getByPlaceholder(he.search.addressPlaceholder)).toBeVisible();

  const search = async () => {
    await page.goto("/");
    await page.getByPlaceholder(he.search.addressPlaceholder).fill(PLACES.find((p) => p.id === "sarona")!.name);
    await page.getByRole("option").first().click();
    await page.getByRole("button", { name: he.search.submit }).click();
    const card = page.getByTestId("recommended-lot-card").filter({ hasText: "Sarona lot" });
    await expect(card).toBeVisible();
    return card;
  };

  let card = await search();
  await card.getByRole("button", { name: he.lot.saveFavorite }).click();
  await expect(card.getByRole("button", { name: he.lot.removeFavorite })).toHaveAttribute("aria-pressed", "true");

  card = await search(); // a new page load: the state comes from the server
  await expect(card.getByRole("button", { name: he.lot.removeFavorite })).toBeVisible();

  await page.getByRole("link", { name: he.nav.savedLots }).first().click();
  const saved = page.getByTestId("saved-lot");
  await expect(saved).toHaveCount(1);
  await expect(saved).toContainText("Sarona lot");
  await expect(saved.getByRole("link", { name: he.lot.navigateLot })).toHaveAttribute("href", /google\.com\/maps/);

  await saved.getByRole("button", { name: he.lot.removeFavorite }).click();
  await expect(page.getByText(he.favorites.empty)).toBeVisible();

  await page.reload(); // still empty from the server
  await expect(page.getByText(he.favorites.empty)).toBeVisible();
});
