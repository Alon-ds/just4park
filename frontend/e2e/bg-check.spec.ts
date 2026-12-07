import { expect, test, type Page } from "@playwright/test";
import { he } from "../src/i18n/he";

async function devLogin(page: Page) {
  await page.goto("/login");
  const email = page.locator('input[type="email"]');
  if (await email.count()) {
    await email.fill("bg-check@test.com");
    const host = page.locator('input[type="checkbox"]');
    if (await host.count()) await host.check();
    const btn = page.locator('button[type="submit"]');
    await expect(btn).toBeEnabled({ timeout: 3000 });
    await btn.click();
    await expect(page).not.toHaveURL(/login/, { timeout: 10000 });
  }
}

const pages: [string, string, string, string][] = [
  ["/login", "login", "h1", he.login.title],
  ["/", "home", "h1", he.search.title],
  ["/bookings", "bookings", "h1", he.bookings.title],
  ["/host", "host", "h1", he.host.createHeading],
  ["/routines", "routines", "h1", he.routines.title],
  ["/chat", "chat", "h1", he.chat.title],
  ["/appeals", "appeals", "h1", he.appeals.title],
  ["/profile", "profile", "h1", he.profile.title],
];

for (const [route, name, landmark, headingText] of pages) {
  test(`${name} page has white background (light mode)`, async ({ page, browserName }) => {
    if (route !== "/login") await devLogin(page);
    const response = await page.goto(route, { waitUntil: "domcontentloaded", timeout: 15000 });
    expect(response?.ok(), `navigation to ${route} failed with ${response?.status()}`).toBeTruthy();

    const heading = page.locator(landmark).first();
    await expect(heading).toBeVisible({ timeout: 5000 });
    await expect(heading).toContainText(headingText);

    const bodyBg = await page.evaluate(() => {
      const style = getComputedStyle(document.body);
      return style.backgroundColor;
    });
    expect(
      bodyBg === "rgb(255, 255, 255)" || bodyBg === "rgb(245, 247, 248)",
      `body background on ${name}: got ${bodyBg}`,
    ).toBeTruthy();

    const mainBg = await page.evaluate(() => {
      const main = document.querySelector("section") || document.querySelector("main");
      if (!main) return null;
      const style = getComputedStyle(main);
      return style.backgroundColor;
    });
    if (mainBg && mainBg !== "rgba(0, 0, 0, 0)") {
      expect(
        mainBg === "rgb(255, 255, 255)" || mainBg === "rgb(245, 247, 248)",
        `main surface on ${name}: got ${mainBg}`,
      ).toBeTruthy();
    }

    await page.screenshot({
      path: `test-results/bg-${browserName}-${name}-light.png`,
      fullPage: true,
    });
  });
}

test("dark OS preference still shows white background", async ({ browser, browserName }) => {
  const ctx = await browser.newContext({ colorScheme: "dark" });
  const page = await ctx.newPage();
  await page.goto("/login");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(he.login.title, {
    timeout: 5000,
  });
  const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  expect(
    bg === "rgb(255, 255, 255)" || bg === "rgb(245, 247, 248)",
    `dark-pref body background: got ${bg}`,
  ).toBeTruthy();
  await page.screenshot({
    path: `test-results/bg-${browserName}-dark-pref.png`,
    fullPage: true,
  });
  await ctx.close();
});
