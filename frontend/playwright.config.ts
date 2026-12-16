import { defineConfig, devices } from "@playwright/test";

/**
 * E2E config for just4park frontend.
 *
 * Prerequisites:
 *   - `npm run dev` (or `npm run preview` after `npm run build`) must be running on port 5173.
 *   - Backend services must be running (docker compose up) for API calls to succeed.
 *
 * Run all E2E tests:
 *   npx playwright test
 *
 * Run a single test file:
 *   npx playwright test e2e/smoke.spec.ts
 *
 * Open headed for debugging:
 *   npx playwright test --headed
 */
const baseURL = process.env.PLAYWRIGHT_BASE_URL || "http://localhost:5173";
const serverURL = new URL(baseURL);

export default defineConfig({
  globalSetup: "./e2e/global-setup.ts",
  testDir: "./e2e",
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL,
    trace: "on-first-retry",
    colorScheme: "light",
    locale: "he-IL",
    timezoneId: "Asia/Jerusalem",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
    {
      name: "mobile-safari",
      use: { ...devices["iPhone 12"], browserName: "webkit" },
    },
  ],
  webServer: {
    command: `npm run dev -- --host ${serverURL.hostname} --port ${serverURL.port || "80"} --strictPort`,
    url: baseURL,
    reuseExistingServer: !process.env.CI,
    env: { VITE_VOICE_ENABLED: "true" },
    timeout: 30_000,
  },
});
