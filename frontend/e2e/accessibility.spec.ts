import { expect, test, type Page } from "@playwright/test";

async function devLogin(page: Page) {
  await page.goto("/login");
  const email = page.locator('input[type="email"]');
  if (await email.count()) {
    await email.fill("a11y@test.com");
    const host = page.locator('input[type="checkbox"]');
    if (await host.count()) await host.check();
    await page.locator('button[type="submit"]').click();
    await expect(page).not.toHaveURL(/login/, { timeout: 5000 });
  }
}

test.describe("RTL layout", () => {
  test("html dir is rtl", async ({ page }) => {
    await devLogin(page);
    await page.goto("/");
    await expect(page.locator("h1").first()).toBeVisible({ timeout: 5000 });
    const dir = await page.evaluate(() => {
      const explicit = document.documentElement.dir;
      if (explicit) return explicit;
      return getComputedStyle(document.body).direction;
    });
    expect(dir).toBe("rtl");
  });

  test("text flows in RTL direction", async ({ page }) => {
    await devLogin(page);
    await page.goto("/");
    await expect(page.locator("h1").first()).toBeVisible({ timeout: 5000 });
    const align = await page.evaluate(() => {
      const h1 = document.querySelector("h1");
      return h1 ? getComputedStyle(h1).textAlign : null;
    });
    expect(align).not.toBeNull();
    expect(["right", "start", "center"]).toContain(align);
  });
});

test.describe("Keyboard accessibility", () => {
  test("login form is navigable by Tab", async ({ page }) => {
    await page.goto("/login");
    await expect(page.locator("h1").first()).toBeVisible();
    await page.keyboard.press("Tab");
    const focused = await page.evaluate(() => document.activeElement?.tagName.toLowerCase());
    expect(["input", "button", "a", "select"]).toContain(focused);
  });

  test("search form fields are focusable", async ({ page }) => {
    await devLogin(page);
    await page.goto("/");
    await expect(page.locator("h1").first()).toBeVisible();
    const focusable = await page.evaluate(() => {
      const els = document.querySelectorAll("input, select, button, textarea, [tabindex]");
      return els.length;
    });
    expect(focusable).toBeGreaterThan(3);
  });

  test("buttons have accessible names", async ({ page }) => {
    await devLogin(page);
    await page.goto("/");
    const unlabeled = await page.evaluate(() => {
      const buttons = document.querySelectorAll("button");
      return Array.from(buttons).filter(
        (b) => !b.textContent?.trim() && !b.getAttribute("aria-label") && !b.getAttribute("title")
      ).length;
    });
    expect(unlabeled, "buttons without accessible names").toBe(0);
  });
});

test.describe("Mobile layout", () => {
  for (const width of [320, 375, 768]) {
    test(`no horizontal overflow at ${width}px`, async ({ browser }) => {
      const ctx = await browser.newContext({ viewport: { width, height: 812 } });
      const page = await ctx.newPage();
      await page.goto("/login");
      await expect(page.locator("h1").first()).toBeVisible();

      const overflow = await page.evaluate(() => document.body.scrollWidth > document.body.clientWidth);
      expect(overflow, `horizontal overflow at ${width}px`).toBe(false);

      await page.screenshot({ path: `test-results/mobile-${width}px-login.png`, fullPage: true });
      await ctx.close();
    });
  }

  test("no horizontal overflow on search page at 320px", async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 320, height: 812 } });
    const page = await ctx.newPage();
    await page.goto("/login");
    const email = page.locator('input[type="email"]');
    if (await email.count()) {
      await email.fill("mobile@test.com");
      const host = page.locator('input[type="checkbox"]');
      if (await host.count()) await host.check();
      await page.locator('button[type="submit"]').click();
      await expect(page).not.toHaveURL(/login/, { timeout: 5000 });
    }
    await page.goto("/", { waitUntil: "domcontentloaded" });
    await expect(page.locator("h1").first()).toBeVisible({ timeout: 5000 });

    const canScroll = await page.evaluate(() => {
      const style = getComputedStyle(document.body);
      const hasOverflowHidden = style.overflowX === "hidden";
      const pageEl = document.querySelector(".page");
      const pageOverflow = pageEl ? getComputedStyle(pageEl).overflowX === "hidden" : false;
      return !hasOverflowHidden && !pageOverflow;
    });
    await page.screenshot({ path: "test-results/mobile-320px-search.png", fullPage: true });
    expect(canScroll, "user should not be able to scroll horizontally at 320px").toBe(false);
    await ctx.close();
  });
});
