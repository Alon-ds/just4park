import { expect, test } from "@playwright/test";
import { he } from "../src/i18n/he";
import { voiceHe } from "../src/lib/voice";

const tokenKey = "j4p_token";
const SARONA = { lat: 32.0719, lon: 34.7872 };

const lot = {
  lot_id: "voice-lot", name: "Voice fixture lot", lat: 32.0725, lon: 34.787,
  address: null, parking_arrival_at: null, destination_arrival_at: null,
  driving: { duration_seconds: null, status: "unavailable", provider: null },
  walking: { duration_seconds: null, status: "unavailable", provider: null },
  price: {
    status: "unavailable", total_agorot: null, billed_hours: null,
    capped_by_daily_maximum: false, unavailable_reason: "Unverified fixture price",
    tariff_confidence: "unknown", tariff_observed_at: null,
  },
  availability: { tier: "UNKNOWN", source: "none", is_stale: false, freshness_minutes: null, confidence: 0 },
  distance_m: 90,
  ranking: {
    score: 0.5, availability_score: 0.5, price_score: 0.5, drive_score: 0.5,
    walk_score: 0.5, distance_score: 0.5, reasons: [], missing: [], limitations: [],
  },
};

const searchResponse = {
  recommendations: [lot], unknown_price_alternatives: [], total_candidates: 1, shortlisted: 1,
  routing_active: false, generated_at: "2030-01-02T08:00:00Z",
  constraint_messages: [], degradation_messages: [],
};

test.beforeEach(async ({ page, browserName }) => {
  test.skip(browserName !== "chromium", "MediaRecorder fixture is only verified in Chromium");
  // Deterministic synthetic microphone: no device, no permission prompt.
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      const ctx = new AudioContext();
      await ctx.resume();
      const osc = ctx.createOscillator();
      const dest = ctx.createMediaStreamDestination();
      osc.connect(dest);
      osc.start();
      return dest.stream;
    };
  });
  await page.addInitScript((key) => localStorage.setItem(key, "fixture-token"), tokenKey);
  await page.route(/^http:\/\/localhost:5173\/api\//, (route) => route.fulfill({
    status: 404, json: { error: { code: "NOT_FOUND", message: "No test fixture registered" } },
  }));
  await page.route("**/api/users/auth/me", (route) => route.fulfill({
    json: { id: "voice-driver", email: "driver@example.test", roles: ["driver"] },
  }));
  await page.route("**/api/users/v1/routines", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [] }));
  await page.route(/https:\/\/[^/]+\.tile\.openstreetmap\.org\//, (route) => route.abort());
});

async function speak(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByRole("button", { name: voiceHe.start }).click();
  await page.getByRole("button", { name: voiceHe.stop }).click();
}

test("one recording locates the driver, routes to Sarona and searches public and private parking", async ({ page, context }) => {
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ latitude: 32.0853, longitude: 34.7818 });
  let uploaded = "";
  await page.route("**/api/assistant/v1/voice/transcriptions", async (route) => {
    uploaded = route.request().headers()["content-type"] ?? "";
    await route.fulfill({ json: { request_id: "voice-e2e", transcript: "תמצא לי חניה ליד שרונה", language: "he-IL" } });
  });
  const arrival = new Date(Date.now() + 12 * 60_000).toISOString();
  await page.route("**/api/lots/v1/navigation/driving-eta", (route) => route.fulfill({
    json: { departure_at: new Date().toISOString(), arrival_at: arrival, duration_seconds: 720, source: "fixture" },
  }));
  let listingSearches = 0;
  await page.route("**/api/marketplace/v1/listings/search**", (route) => {
    listingSearches += 1;
    return route.fulfill({ json: [] });
  });
  let searchBody: { destination: { lat: number; lon: number }; origin: { lat: number; lon: number } } | null = null;
  await page.route("**/api/lots/v1/lots/search/v2", async (route) => {
    searchBody = route.request().postDataJSON();
    await route.fulfill({ json: searchResponse });
  });

  await speak(page);
  await expect(page.getByTestId("recommended-lot-card")).toContainText(lot.name);
  await expect(page.getByText(voiceHe.drivingFound("שרונה", 1))).toBeVisible();
  await expect(page.getByRole("button", { name: voiceHe.confirmSearch })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: he.search.listingsHeading })).toBeVisible();
  expect(uploaded).toContain("multipart/form-data");
  expect(searchBody!.destination).toEqual(SARONA);
  expect(searchBody!.origin).toMatchObject({ lat: 32.0853, lon: 34.7818 });
  expect(listingSearches).toBe(1);
  await expect(page.getByPlaceholder(he.search.addressPlaceholder)).toHaveValue("שרונה");
});

test("without a position the public results come with the private parking card", async ({ page }) => {
  await page.route("**/api/assistant/v1/voice/transcriptions", (route) => route.fulfill({
    json: { request_id: "voice-e2e", transcript: "חניה ליד שרונה", language: "he-IL" },
  }));
  await page.route("**/api/lots/v1/lots/search/v2", (route) => route.fulfill({ json: searchResponse }));
  await speak(page);
  await expect(page.getByTestId("recommended-lot-card")).toContainText(lot.name);
  await expect(page.getByText(voiceHe.locationFailed)).toBeVisible();
  await expect(page.getByRole("button", { name: he.search.useMyLocation })).toBeVisible();
});

test("an unknown destination does not search and manual search still works", async ({ page }) => {
  await page.route("**/api/assistant/v1/voice/transcriptions", (route) => route.fulfill({
    json: { request_id: "voice-e2e", transcript: "חניה ליד הר הצופים", language: "he-IL" },
  }));
  let searches = 0;
  await page.route("**/api/lots/v1/lots/search/v2", async (route) => {
    searches += 1;
    await route.fulfill({ json: searchResponse });
  });

  await speak(page);
  await expect(page.getByText(new RegExp(voiceHe.notUnderstood))).toBeVisible();
  await expect(page.getByRole("button", { name: voiceHe.confirmSearch })).toHaveCount(0);
  expect(searches).toBe(0);

  await page.getByPlaceholder(he.search.addressPlaceholder).click();
  await page.getByRole("option").first().click();
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  await expect(page.getByTestId("recommended-lot-card")).toContainText(lot.name);
  expect(searches).toBe(1);
});

test("a transcription outage keeps manual search available", async ({ page }) => {
  await page.route("**/api/assistant/v1/voice/transcriptions", (route) => route.fulfill({
    status: 503, json: { error: { code: "VOICE_TRANSCRIPTION_UNAVAILABLE", message: "x" } },
  }));
  await speak(page);
  await expect(page.getByText(voiceHe.transcriptionFailed)).toBeVisible();
  await expect(page.getByPlaceholder(he.search.addressPlaceholder)).toBeEnabled();
});
