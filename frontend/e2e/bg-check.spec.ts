import { expect, test, type Page } from "@playwright/test";

async function devLogin(page: Page) {
  await page.goto("/login");
  const email = page.locator('input[type="email"]');
  if (await email.count()) {
    await email.fill("bg-check@test.com");
    const host = page.locator('input[type="checkbox"]');
    if (await host.count()) await host.check();
    await page.locator('button[type="submit"]').click();
    await expect(page).not.toHaveURL(/login/, { timeout: 5000 });
  }
}

const pages: [string, string, string][] = [
  ["/login", "login", "h1"],
  ["/", "home", "h1"],
  ["/bookings", "bookings", "h1"],
  ["/host", "host", "h1"],
  ["/routines", "routines", "h1"],
  ["/chat", "chat", "h1"],
  ["/appeals", "appeals", "h1"],
  ["/profile", "profile", "h1"],
];

for (const [route, name, landmark] of pages) {
  test(`${name} page has white background (light mode)`, async ({ page, browserName }) => {
    if (route !== "/login") await devLogin(page);
    await page.goto(route, { waitUntil: "domcontentloaded", timeout: 15000 });
    await expect(page.locator(landmark).first()).toBeVisible({ timeout: 5000 });

    const bodyBg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    expect(bodyBg, `body on ${name}`).toBe("rgb(255, 255, 255)");

    const mainBg = await page.evaluate(() => {
      const main = document.querySelector("section") || document.querySelector("main");
      return main ? getComputedStyle(main).backgroundColor : null;
    });
    if (mainBg && mainBg !== "rgba(0, 0, 0, 0)") {
      expect(mainBg, `main surface on ${name}`).toBe("rgb(255, 255, 255)");
    }

    await page.screenshot({ path: `test-results/bg-${browserName}-${name}.png`, fullPage: true });
  });
}

test("dark OS preference still shows white background", async ({ browser, browserName }) => {
  const ctx = await browser.newContext({ colorScheme: "dark" });
  const page = await ctx.newPage();
  await page.goto("/login");
  await expect(page.locator("h1").first()).toBeVisible({ timeout: 5000 });
  const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  expect(bg).toBe("rgb(255, 255, 255)");
  await page.screenshot({ path: `test-results/bg-${browserName}-dark-pref.png`, fullPage: true });
  await ctx.close();
});
