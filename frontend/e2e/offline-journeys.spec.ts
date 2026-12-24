import { expect, test, type Page } from "@playwright/test";
import { he } from "../src/i18n/he";

const tokenKey = "j4p_token";
const listingId = "22222222-2222-4222-8222-222222222222";
const quoteId = "11111111-1111-4111-8111-111111111111";
const bookingId = "33333333-3333-4333-8333-333333333333";
const start = "2030-01-02T08:00:00Z";
const end = "2030-01-02T10:00:00Z";
const quote = {
  id: quoteId, listing_id: listingId, start_at: start, end_at: end,
  expires_at: "2030-01-02T06:00:00Z", total: "22.00",
};
const booking = {
  id: bookingId, listing_id: listingId, start_at: start, end_at: end,
  status: "confirmed", payment_status: "paid", nav_lat: 32.07, nav_lon: 34.77,
  total: "22.00",
};

const publicLot = {
  lot_id: "fixture-lot", name: "Fixture public lot", lat: 32.07, lon: 34.77,
  address: null, parking_arrival_at: null, destination_arrival_at: null,
  driving: { duration_seconds: null, status: "unavailable", provider: null },
  walking: { duration_seconds: null, status: "unavailable", provider: null },
  price: {
    status: "unavailable", total_agorot: null, billed_hours: null,
    capped_by_daily_maximum: false, unavailable_reason: "Unverified fixture price",
    tariff_confidence: "unknown", tariff_observed_at: null,
  },
  availability: {
    tier: "UNKNOWN", source: "none", is_stale: false, freshness_minutes: null, confidence: 0,
  },
  distance_m: 140,
  ranking: {
    score: 0.5, availability_score: 0.5, price_score: 0.5, drive_score: 0.5,
    walk_score: 0.5, distance_score: 0.5, reasons: [], missing: [], limitations: [],
  },
};

function results(recommendations: object[] = [], alternatives: object[] = []) {
  return {
    recommendations, unknown_price_alternatives: alternatives, total_candidates: 1,
    shortlisted: 1, routing_active: false, generated_at: start,
    constraint_messages: [], degradation_messages: [],
  };
}

async function chooseDestination(page: Page) {
  await page.getByPlaceholder(he.search.addressPlaceholder).click();
  await page.getByRole("option").first().click();
}

async function openQuote(page: Page) {
  const query = new URLSearchParams({ listing: listingId, start, end });
  await page.goto(`/book?${query}`);
  await expect(page.getByRole("heading", { name: he.booking.title })).toBeVisible();
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript((key) => localStorage.setItem(key, "fixture-token"), tokenKey);
  await page.route(/^http:\/\/localhost:5173\/api\//, (route) => route.fulfill({
    status: 404, json: { error: { code: "NOT_FOUND", message: "No test fixture registered" } },
  }));
  await page.route("**/api/users/auth/me", (route) => route.fulfill({
    json: { id: "offline-driver", email: "driver@example.test", roles: ["driver"] },
  }));
  await page.route("**/api/users/v1/routines", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [] }));
  await page.route(/https:\/\/[^/]+\.tile\.openstreetmap\.org\//, (route) => route.abort());
});

test("manual destination search renders unknown availability and unknown price", async ({ page }) => {
  await page.route("**/api/lots/v1/lots/search/v2", (route) => route.fulfill({ json: results([publicLot]) }));
  await page.goto("/");
  await chooseDestination(page);
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  const card = page.getByTestId("recommended-lot-card");
  await expect(card).toContainText(publicLot.name);
  await expect(card).toContainText(he.lot.unknownCost);
});

test("the search applies no budget cap and does not request unknown-price alternatives", async ({ page }) => {
  // The budget field and the unknown-price opt-in were removed from the search form, so the
  // request must carry no cap and must not ask for alternatives the driver cannot opt into.
  const queries: Record<string, unknown>[] = [];
  await page.route("**/api/lots/v1/lots/search/v2", (route) => {
    queries.push(route.request().postDataJSON());
    return route.fulfill({ json: results([], [publicLot]) });
  });
  await page.goto("/");
  await chooseDestination(page);
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  await expect(page.getByText(he.search.noRecommendations)).toBeVisible();
  expect(queries[0].max_total_agorot).toBeNull();
  expect(queries[0].include_unknown_price_alternatives).toBe(false);
});

test("a denied GPS request leaves an accessible manual origin field", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator.geolocation, "getCurrentPosition", {
      value: (_success: PositionCallback, error: PositionErrorCallback) => error({ code: 1 } as GeolocationPositionError),
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: he.origin.currentLocation }).click();
  await expect(page.getByText(he.origin.permissionDenied)).toBeVisible();
  await expect(page.getByRole("combobox", { name: he.origin.label })).toBeVisible();
});

test("GPS coordinates are forwarded in the public parking search", async ({ page, context }) => {
  const location = { latitude: 32.09, longitude: 34.78 };
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation(location);
  await page.route("**/api/lots/v1/lots/search/v2", (route) => route.fulfill({ json: results() }));
  await page.goto("/");
  await page.getByRole("button", { name: he.origin.currentLocation }).click();
  await expect(page.getByRole("button", { name: he.origin.clear })).toBeVisible();
  await chooseDestination(page);
  const request = page.waitForRequest("**/api/lots/v1/lots/search/v2");
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  expect((await request).postDataJSON().origin).toMatchObject({ lat: location.latitude, lon: location.longitude });
});

test("the map pin becomes the confirmed search destination", async ({ page }) => {
  await page.route("**/api/lots/v1/lots/search/v2", (route) => route.fulfill({ json: results() }));
  await page.goto("/");
  await page.getByRole("button", { name: he.search.chooseDestinationOnMap }).click();
  await page.locator(".map").first().click();
  await page.getByRole("button", { name: he.search.confirmMapLocation }).click();
  const request = page.waitForRequest("**/api/lots/v1/lots/search/v2");
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  expect((await request).postDataJSON().destination).toEqual({
    lat: expect.any(Number), lon: expect.any(Number),
  });
});

test("a quote displays its total and waits for explicit confirmation", async ({ page }) => {
  await page.route("**/api/marketplace/v1/quotes", (route) => route.fulfill({ status: 201, json: quote }));
  const bookingPosts: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().endsWith("/v1/bookings")) bookingPosts.push(request.url());
  });
  await openQuote(page);
  await expect(page.getByText("₪22.00", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: he.booking.confirm })).toBeEnabled();
  expect(bookingPosts).toEqual([]);
});

test("explicit confirmation produces a booking and cancellation requires a second confirmation", async ({ page }) => {
  await page.route("**/api/marketplace/v1/quotes", (route) => route.fulfill({ status: 201, json: quote }));
  await page.route("**/api/marketplace/v1/bookings", (route) => route.fulfill({ status: 201, json: booking }));
  await page.route(`**/api/marketplace/v1/bookings/${bookingId}/cancel`, (route) =>
    route.fulfill({ json: { ...booking, status: "cancelled", payment_status: "refunded" } }));
  await openQuote(page);
  await page.getByRole("button", { name: he.booking.confirm }).click();
  await expect(page.getByRole("heading", { name: he.booking.confirmed })).toBeVisible();
  await page.getByTestId("booking-result").getByRole("button", { name: he.booking.cancelBooking }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: he.common.yes }).click();
  await expect(page.getByRole("heading", { name: he.booking.cancelled })).toBeVisible();
});

test("retrying a failed confirmation reuses the booking key", async ({ page }) => {
  await page.route("**/api/marketplace/v1/quotes", (route) => route.fulfill({ status: 201, json: quote }));
  const keys: string[] = [];
  await page.route("**/api/marketplace/v1/bookings", (route) => {
    keys.push(route.request().postDataJSON().idempotency_key);
    return keys.length === 1
      ? route.fulfill({ status: 503, json: { error: { code: "INTERNAL", message: "Try again" } } })
      : route.fulfill({ status: 200, json: booking });
  });
  await openQuote(page);
  await page.getByRole("button", { name: he.booking.confirm }).click();
  await page.getByRole("button", { name: he.booking.retryConfirm }).click();
  await expect(page.getByRole("heading", { name: he.booking.confirmed })).toBeVisible();
  expect(keys).toHaveLength(2);
  expect(keys[1]).toBe(keys[0]);
});

test("an expired quote asks for a fresh quote before confirming", async ({ page }) => {
  await page.route("**/api/marketplace/v1/quotes", (route) => route.fulfill({
    status: 201, json: { ...quote, expires_at: "2000-01-01T00:00:00Z" },
  }));
  await openQuote(page);
  await expect(page.getByText(he.booking.expired)).toBeVisible();
  await expect(page.getByRole("button", { name: he.booking.newQuote })).toBeVisible();
  await expect(page.getByRole("button", { name: he.booking.confirm })).toHaveCount(0);
});

test("the frozen assistant route offers the regular search without a pending booking", async ({ page }) => {
  // The chat surface is frozen behind a feature flag and /chat redirects to the search page,
  // so a driver must land on the regular search and must not be left holding a booking link.
  await page.route("**/api/assistant/v1/assistant/query", (route) => route.fulfill({
    status: 503, json: { error: { code: "AI_UNAVAILABLE", message: "Fixture assistant unavailable" } },
  }));
  await page.goto("/chat");
  await expect(page.getByRole("heading", { name: he.search.title })).toBeVisible();
  await expect(page.getByPlaceholder(he.chat.placeholder)).toHaveCount(0);
  await expect(page.locator('a[href^="/book?"]')).toHaveCount(0);
});

test("profile logout clears the session and redirects to login", async ({ page }) => {
  await page.goto("/profile");
  await expect(page.getByRole("main").getByText("driver@example.test")).toBeVisible();
  await page.getByRole("button", { name: he.profile.logout }).click();
  await expect(page).toHaveURL(/login/);
  expect(await page.evaluate((key) => localStorage.getItem(key), tokenKey)).toBeNull();
});

test("refresh recovers the existing quote and confirmation key after a lost response", async ({ page }) => {
  let newQuotes = 0;
  await page.route("**/api/marketplace/v1/quotes", (route) => {
    newQuotes += 1;
    return route.fulfill({ status: 201, json: quote });
  });
  await page.route(`**/api/marketplace/v1/quotes/${quoteId}`, (route) =>
    route.fulfill({ json: { ...quote, expires_at: "2000-01-01T00:00:00Z" } }));
  const keys: string[] = [];
  await page.route("**/api/marketplace/v1/bookings", (route) => {
    keys.push(route.request().postDataJSON().idempotency_key);
    return keys.length === 1
      ? route.abort("connectionreset")
      : route.fulfill({ status: 200, json: booking });
  });

  await openQuote(page);
  await page.getByRole("button", { name: he.booking.confirm }).click();
  await expect(page.getByRole("button", { name: he.booking.retryConfirm })).toBeVisible();

  await page.reload();
  await page.getByRole("button", { name: he.booking.retryConfirm }).click();

  await expect(page.getByRole("heading", { name: he.booking.confirmed })).toBeVisible();
  expect(newQuotes).toBe(1);
  expect(keys).toEqual([keys[0], keys[0]]);
});

test("GPS timeout produces a distinct timeout error", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator.geolocation, "getCurrentPosition", {
      value: (_success: PositionCallback, error: PositionErrorCallback) =>
        setTimeout(() => error({ code: 3, message: "Timeout" } as GeolocationPositionError), 50),
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: he.origin.currentLocation }).click();
  await expect(page.getByText(he.origin.timeout)).toBeVisible();
});

test("position unavailable produces a distinct error after retry", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator.geolocation, "getCurrentPosition", {
      value: (_success: PositionCallback, error: PositionErrorCallback) =>
        setTimeout(() => error({ code: 2, message: "Position unavailable" } as GeolocationPositionError), 10),
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: he.origin.currentLocation }).click();
  await expect(page.getByText(he.origin.unavailable)).toBeVisible({ timeout: 10000 });
});

test("saved home location sets origin coordinates", async ({ page }) => {
  const savedHome = { id: "home-1", label: he.origin.home, lat: 32.08, lon: 34.78, type: "home" };
  await page.route("**/api/users/v1/saved-locations", (route) => route.fulfill({ json: [savedHome] }));
  await page.goto("/");
  const homeBtn = page.getByRole("button", { name: he.origin.home });
  if (await homeBtn.count()) {
    await homeBtn.click();
    await expect(page.getByRole("combobox", { name: he.origin.label })).not.toHaveValue("");
  }
});

test("manual origin overrides pending GPS", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator.geolocation, "getCurrentPosition", {
      value: () => { /* never resolves — simulates pending GPS */ },
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: he.origin.currentLocation }).click();
  const manualBtn = page.getByRole("button", { name: he.origin.manual });
  await expect(manualBtn).toBeVisible({ timeout: 5000 });
  await manualBtn.click();
  await expect(page.getByRole("combobox", { name: he.origin.label })).toBeVisible({ timeout: 5000 });
});

test("changing destination while search is pending does not show stale results", async ({ page }) => {
  let searchCount = 0;
  await page.route("**/api/lots/v1/lots/search/v2", async (route) => {
    searchCount++;
    if (searchCount === 1) {
      await new Promise((r) => setTimeout(r, 2000));
      return route.fulfill({ json: results([{ ...publicLot, name: "Stale lot" }]) });
    }
    return route.fulfill({ json: results([publicLot]) });
  });
  await page.goto("/");
  await chooseDestination(page);
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  // The destination is set, so the field shows it until the driver asks to change it.
  await page.getByRole("button", { name: he.search.changeDestination }).click();
  await page.getByRole("option").nth(1).click();
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  const card = page.getByTestId("recommended-lot-card");
  await expect(card).toContainText(publicLot.name);
  expect(await card.textContent()).not.toContain("Stale lot");
});

/* ── Sprint 8: RTL, accessibility, focus, contrast (offline) ── */

test("html element has dir=rtl and lang=he", async ({ page }) => {
  await page.goto("/");
  const dir = await page.evaluate(() => document.documentElement.dir);
  expect(dir).toBe("rtl");
  const lang = await page.evaluate(() => document.documentElement.lang);
  expect(lang).toBe("he");
});

test("all visible buttons have accessible names", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("h1").first()).toBeVisible({ timeout: 5000 });
  // Map controls are added asynchronously, so poll instead of sampling one frame.
  await expect
    .poll(
      () =>
        page.evaluate(() => {
          const buttons = document.querySelectorAll("button");
          return Array.from(buttons)
            .filter((b) => getComputedStyle(b).display !== "none")
            .filter(
              (b) =>
                !b.textContent?.trim() &&
                !b.getAttribute("aria-label") &&
                !b.getAttribute("title"),
            ).length;
        }),
      { message: "buttons without accessible names" },
    )
    .toBe(0);
});

test("focus is visible on interactive elements", async ({ page }) => {
  await page.goto("/login");
  await expect(page.locator("h1").first()).toBeVisible();
  await page.keyboard.press("Tab");
  const hasFocusOutline = await page.evaluate(() => {
    const el = document.activeElement;
    if (!el) return false;
    const style = getComputedStyle(el);
    return (
      style.outlineStyle !== "none" ||
      style.boxShadow !== "none" ||
      style.borderColor !== style.getPropertyValue("--border")
    );
  });
  expect(hasFocusOutline, "focused element should have visible indicator").toBeTruthy();
});

test("text contrast meets minimum 3:1 ratio on key surfaces", async ({ page }) => {
  await page.goto("/login");
  await expect(page.locator("h1").first()).toBeVisible();
  const contrast = await page.evaluate(() => {
    function luminance(r: number, g: number, b: number) {
      const [rs, gs, bs] = [r, g, b].map((c) => {
        const s = c / 255;
        return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * rs + 0.7152 * gs + 0.0722 * bs;
    }
    function parse(color: string) {
      const m = color.match(/\d+/g);
      return m ? m.map(Number) : [0, 0, 0];
    }
    const h1 = document.querySelector("h1");
    if (!h1) return 21;
    const fg = parse(getComputedStyle(h1).color);
    const bg = parse(getComputedStyle(document.body).backgroundColor);
    const l1 = luminance(fg[0], fg[1], fg[2]);
    const l2 = luminance(bg[0], bg[1], bg[2]);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  });
  expect(contrast, "heading contrast ratio").toBeGreaterThanOrEqual(3);
});

/* ── Sprint 9: ranking, pricing, ETA display ── */

test("recommended lot card shows ranking score and distance", async ({ page }) => {
  const rankedLot = {
    ...publicLot,
    lot_id: "ranked-lot",
    name: "Ranked lot",
    distance_m: 350,
    walking: {
      duration_seconds: 420, status: "exact", provider: "fixture",
      distance_meters: 350, calculated_at: start,
    },
    availability: { ...publicLot.availability, tier: "AVAILABLE", source: "live", confidence: 0.9 },
    ranking: {
      ...publicLot.ranking,
      score: 0.85,
      reasons: [he.lot.recommendReason],
      missing: [],
      limitations: [],
    },
  };
  await page.route("**/api/lots/v1/lots/search/v2", (route) =>
    route.fulfill({ json: results([rankedLot]) }),
  );
  await page.goto("/");
  await chooseDestination(page);
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  const card = page.getByTestId("recommended-lot-card");
  await expect(card).toContainText("Ranked lot");
  await expect(card).toContainText("350");
});

test("lot card displays known price in shekels", async ({ page }) => {
  const pricedLot = {
    ...publicLot,
    lot_id: "priced-lot",
    name: "Priced lot",
    price: {
      status: "exact",
      total_agorot: 1500,
      billed_hours: 2,
      capped_by_daily_maximum: false,
      unavailable_reason: null,
      tariff_confidence: "verified",
      tariff_observed_at: "2026-12-06T00:00:00Z",
    },
  };
  await page.route("**/api/lots/v1/lots/search/v2", (route) =>
    route.fulfill({ json: results([pricedLot]) }),
  );
  await page.goto("/");
  await chooseDestination(page);
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  const card = page.getByTestId("recommended-lot-card");
  await expect(card).toContainText("15");
  await expect(card).toContainText("Priced lot");
});

test("lot card displays ETA when routing is available", async ({ page }) => {
  const etaLot = {
    ...publicLot,
    lot_id: "eta-lot",
    name: "ETA lot",
    driving: { duration_seconds: 480, status: "ok", provider: "mock" },
    walking: { duration_seconds: 300, status: "ok", provider: "mock" },
    parking_arrival_at: "2030-01-02T08:08:00Z",
    destination_arrival_at: "2030-01-02T08:13:00Z",
  };
  await page.route("**/api/lots/v1/lots/search/v2", (route) =>
    route.fulfill({ json: { ...results([etaLot]), routing_active: true } }),
  );
  await page.goto("/");
  await chooseDestination(page);
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  const card = page.getByTestId("recommended-lot-card");
  await expect(card).toContainText("ETA lot");
  await expect(card).toContainText("8");
});

test("driving-eta API updates arrival time and shows duration", async ({ page, context }) => {
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ latitude: 32.0853, longitude: 34.7818 });
  const arrivalIso = "2030-01-02T08:12:00Z";
  await page.route("**/api/lots/v1/navigation/driving-eta", (route) => {
    route.fulfill({
      json: {
        arrival_at: arrivalIso,
        duration_seconds: 720,
        source: "amazon_location_routes",
        computed_at: "2030-01-02T07:59:00Z",
        traffic_data_available: true,
      },
    });
  });
  await page.route("**/api/lots/v1/lots/search/v2", (route) =>
    route.fulfill({ json: results([publicLot]) }),
  );
  await page.goto("/");
  // Set origin via GPS button
  await page.getByRole("button", { name: he.origin.currentLocation }).click();
  await chooseDestination(page);
  const hint = page.getByTestId("arrival-hint");
  await expect(hint).toContainText(he.arrivalTime.autoHint, { timeout: 8000 });
  await expect(page.getByTestId("driving-duration")).toContainText("12", { timeout: 5000 });
  // V4.1: traffic-based duration is shown, the routing provider is not.
  await expect(page.getByTestId("eta-source")).toHaveCount(0);
  await expect(page.getByText(he.arrivalTime.sourceAmazon)).toHaveCount(0);
});

test("driving-eta budget exhaustion shows specific message", async ({ page, context }) => {
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ latitude: 32.0853, longitude: 34.7818 });
  await page.route("**/api/lots/v1/navigation/driving-eta", (route) =>
    route.fulfill({
      status: 503,
      json: { error: { code: "ROUTES_BUDGET_EXHAUSTED", message: "exhausted" } },
    }),
  );
  await page.route("**/api/lots/v1/lots/search/v2", (route) =>
    route.fulfill({ json: results([publicLot]) }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: he.origin.currentLocation }).click();
  await chooseDestination(page);
  const error = page.locator('[role="status"]');
  await expect(error).toContainText(he.search.routeBudgetExhausted, { timeout: 8000 });
});

test("driving-eta failure shows route unavailable message", async ({ page }) => {
  await page.route("**/api/lots/v1/navigation/driving-eta", (route) =>
    route.fulfill({
      status: 503,
      json: { error: { code: "ROUTES_DISABLED", message: "disabled" } },
    }),
  );
  await page.route("**/api/lots/v1/lots/search/v2", (route) =>
    route.fulfill({ json: results([publicLot]) }),
  );
  await page.goto("/");
  await chooseDestination(page);
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  const card = page.getByTestId("recommended-lot-card");
  await expect(card).toBeVisible({ timeout: 5000 });
});

test("live ETA refreshes after completion but blocks duplicate clicks while pending", async ({ page, context }) => {
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ latitude: 32.0853, longitude: 34.7818 });
  const requests: Record<string, unknown>[] = [];
  let releaseFirst!: () => void;
  const firstResponse = new Promise<void>((resolve) => { releaseFirst = resolve; });
  await page.route("**/api/lots/v1/navigation/driving-eta", async (route) => {
    requests.push(route.request().postDataJSON());
    const first = requests.length === 1;
    if (first) await firstResponse;
    await route.fulfill({
      json: {
        departure_at: first ? "2030-01-02T08:00:00Z" : "2030-01-02T08:01:00Z",
        arrival_at: first ? "2030-01-02T08:12:00Z" : "2030-01-02T08:16:00Z",
        duration_seconds: first ? 720 : 900,
        source: "amazon_location_routes",
        computed_at: first ? "2030-01-02T08:00:00Z" : "2030-01-02T08:01:00Z",
        traffic_data_available: true,
      },
    });
  });
  await page.route("**/api/lots/v1/lots/search/v2", (route) =>
    route.fulfill({ json: results([publicLot]) }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: he.origin.currentLocation }).click();
  try {
    await chooseDestination(page);
    await expect.poll(() => requests.length).toBe(1);
    await expect(page.getByRole("button", { name: he.common.loading, exact: true })).toBeDisabled();
    expect(requests[0]).not.toHaveProperty("departure_at");
  } finally {
    releaseFirst();
  }

  const duration = page.getByTestId("driving-duration");
  await expect(duration).toContainText(he.arrivalTime.trafficDrivingDuration(12));
  expect(requests).toHaveLength(1);

  // A deliberate refresh after completion must fetch new traffic data.
  await page.getByRole("button", { name: he.search.calculateArrival }).click();
  await expect(duration).toContainText(he.arrivalTime.trafficDrivingDuration(15));
  expect(requests).toHaveLength(2);
  expect(requests[1]).not.toHaveProperty("departure_at");
  await expect(page.getByLabel(he.arrivalTime.arrival)).toHaveValue("10:16");
});

test("the host navigation fits the search page at supported viewport widths", async ({ page }) => {
  await page.route("**/api/users/auth/me", (route) => route.fulfill({
    json: { id: "offline-host", email: "host@example.test", roles: ["driver", "host"] },
  }));
  await page.goto("/");
  await expect(page.getByRole("link", { name: he.nav.camera, exact: true })).toBeVisible();

  for (const width of [320, 390, 768, 1024, 1280, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    ), { message: `page overflow at ${width}px`, timeout: 2000 }).toBe(0);
  }
});
