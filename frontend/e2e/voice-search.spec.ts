import { expect, test, type Page } from "@playwright/test";
import { he } from "../src/i18n/he";

// Hebrew test strings are written as Unicode escapes (repo rule: English-only source).
const SAY_SARONA = "\u05ea\u05de\u05e6\u05d0 \u05dc\u05d9 \u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05e9\u05e8\u05d5\u05e0\u05d4";
const SARONA = { lat: 32.0719, lon: 34.7872 };

const lot = {
  lot_id: "voice-e2e-lot", name: "Voice E2E lot", lat: 32.07, lon: 34.78,
  address: null, parking_arrival_at: null, destination_arrival_at: null,
  driving: { duration_seconds: null, status: "unavailable", provider: null },
  walking: { duration_seconds: null, status: "unavailable", provider: null },
  price: { status: "unavailable", total_agorot: null, billed_hours: null,
    capped_by_daily_maximum: false, unavailable_reason: "Unverified tariff",
    tariff_source: null, tariff_source_url: null, tariff_verified_at: null,
    tariff_confidence: "unknown", tariff_observed_at: null,
    applied_tariff_rules: [], limitations: ["Unverified tariff"] },
  availability: { tier: "UNKNOWN", source: "none", is_stale: false, freshness_minutes: null, confidence: 0 },
  distance_m: 100,
  ranking: { score: 0.5, availability_score: 0.5, price_score: 0.5, drive_score: 0.5,
    walk_score: 0.5, distance_score: 0.5, reasons: [], missing: [], limitations: [] },
};
const searchResponse = {
  recommendations: [lot], unknown_price_alternatives: [], total_candidates: 1, shortlisted: 1,
  routing_active: false, generated_at: new Date().toISOString(), constraint_messages: [], degradation_messages: [],
};

// A fake microphone only exists in Chromium; WebKit/iPhone needs a physical-device check.
test.skip(({ browserName }) => browserName !== "chromium", "fake microphone is Chromium-only");
test.use({
  permissions: ["microphone"],
  launchOptions: {
    args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"],
    executablePath: process.env.E2E_CHROMIUM_PATH || undefined,
  },
});

async function mockApp(page: Page) {
  await page.route("**/api/users/auth/me", (route) => route.fulfill({
    json: { id: "e2e-user", email: "e2e@example.test", roles: ["driver"] },
  }));
  await page.route("**/api/users/v1/routines", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/marketplace/v1/listings/search**", (route) => route.fulfill({ json: [] }));
  await page.addInitScript(() => localStorage.setItem("j4p_token", "e2e-token"));
}

async function speak(page: Page) {
  await page.getByRole("button", { name: he.voice.startAria }).click();
  await expect(page.getByRole("button", { name: he.voice.stop })).toBeVisible();
  await page.waitForTimeout(1200);
  await page.getByRole("button", { name: he.voice.stop }).click();
}

test("voice request transcribes, confirms the place and shows real search results", async ({ page }) => {
  await mockApp(page);
  let transcribeContentType = "";
  await page.route("**/api/assistant/v1/voice/transcribe", (route) => {
    transcribeContentType = route.request().headers()["content-type"] ?? "";
    return route.fulfill({ json: { transcript: SAY_SARONA, language: "he-IL", duration_ms: 1200 } });
  });
  const searchBodies: Array<{ destination: { lat: number; lon: number } }> = [];
  await page.route("**/api/lots/v1/lots/search/v2", (route) => {
    searchBodies.push(route.request().postDataJSON());
    return route.fulfill({ json: searchResponse });
  });

  await page.goto("/");
  await speak(page);

  await expect(page.getByLabel(he.voice.transcriptLabel)).toHaveValue(SAY_SARONA);
  expect(transcribeContentType).toContain("multipart/form-data");
  expect(searchBodies).toHaveLength(0);

  await page.getByRole("button", { name: he.voice.confirmDestination }).click();

  await expect(page.getByText("Voice E2E lot")).toBeVisible();
  expect(searchBodies).toHaveLength(1);
  expect(searchBodies[0].destination).toEqual(SARONA);
});

test("microphone permission denied leaves manual search usable", async ({ page }) => {
  await mockApp(page);
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException("denied", "NotAllowedError"));
  });
  await page.goto("/");

  await page.getByRole("button", { name: he.voice.startAria }).click();

  await expect(page.getByRole("alert")).toHaveText(he.voice.denied);
  await expect(page.getByPlaceholder(he.search.addressPlaceholder)).toBeEditable();
});

test("a network failure during transcription keeps manual search usable", async ({ page }) => {
  await mockApp(page);
  await page.route("**/api/assistant/v1/voice/transcribe", (route) => route.abort("connectionrefused"));
  await page.goto("/");

  await speak(page);

  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByLabel(he.voice.transcriptLabel)).toHaveCount(0);
  await expect(page.getByPlaceholder(he.search.addressPlaceholder)).toBeEditable();
  await expect(page.getByRole("button", { name: he.voice.startAria })).toBeEnabled();
});

test("an unavailable voice service shows its Hebrew message", async ({ page }) => {
  await mockApp(page);
  await page.route("**/api/assistant/v1/voice/transcribe", (route) => route.fulfill({
    status: 503,
    json: { error: { code: "VOICE_UNAVAILABLE", message: "Voice search is not available", details: null } },
  }));
  await page.goto("/");

  await speak(page);

  await expect(page.getByRole("alert")).toHaveText(
    "\u05d4\u05d7\u05d9\u05e4\u05d5\u05e9 \u05d4\u05e7\u05d5\u05dc\u05d9 \u05d0\u05d9\u05e0\u05d5 \u05d6\u05de\u05d9\u05df \u05db\u05e8\u05d2\u05e2. \u05d0\u05e4\u05e9\u05e8 \u05dc\u05d4\u05d6\u05d9\u05df \u05d9\u05e2\u05d3 \u05d9\u05d3\u05e0\u05d9\u05ea.",
  );
});

test("a follow-up voice command re-sorts the current results without searching again", async ({ page }) => {
  await mockApp(page);
  const transcripts = [SAY_SARONA, "find cheaper parking"];
  await page.route("**/api/assistant/v1/voice/transcribe", (route) => route.fulfill({
    json: { transcript: transcripts.shift(), language: "he-IL", duration_ms: 1200 },
  }));
  const priced = (id: string, name: string, agorot: number) => ({
    ...lot,
    lot_id: id,
    name,
    price: { ...lot.price, status: "exact", total_agorot: agorot, tariff_confidence: "verified",
      unavailable_reason: null, limitations: [] },
  });
  let searches = 0;
  await page.route("**/api/lots/v1/lots/search/v2", (route) => {
    searches += 1;
    return route.fulfill({ json: { ...searchResponse, recommendations: [
      priced("lot-expensive", "Expensive lot", 5000),
      priced("lot-cheap", "Cheap lot", 1000),
    ] } });
  });

  await page.goto("/");
  await speak(page);
  await page.getByRole("button", { name: he.voice.confirmDestination }).click();
  await expect(page.getByTestId("recommended-lot-card").first()).toContainText("Expensive lot");

  await speak(page);

  await expect(page.getByText(he.voice.followUp.sortedByPrice)).toBeVisible();
  await expect(page.getByTestId("recommended-lot-card").first()).toContainText("Cheap lot");
  expect(searches).toBe(1);
});

