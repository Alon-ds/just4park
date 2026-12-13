/**
 * Real-backend user journeys. Nothing is mocked in the browser.
 *
 * Needs a disposable local stack (ENV=dev for dev-login) with seeded public lots and
 * disabled assistant and ticket extraction. Enable request booking only in this
 * disposable stack to run the approval journey. Skipped unless E2E_REAL_BACKEND=1, because it writes data.
 */
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { he } from "../src/i18n/he";

test.skip(process.env.E2E_REAL_BACKEND !== "1", "needs a disposable local backend");

const run = Date.now().toString(36);
const mail = (name: string) => `e2e-${name}-${run}@example.test`;
const DESTINATION = { lat: 32.0786, lon: 34.774 };

async function apiToken(request: APIRequestContext, email: string, roles = ["driver"]) {
  const res = await request.post("/api/users/auth/dev-login", { data: { email, roles } });
  expect(res.ok()).toBeTruthy();
  return { Authorization: `Bearer ${(await res.json()).access_token}` };
}

async function signIn(page: Page, email: string, host = false) {
  await page.goto("/login");
  const form = page.getByRole("form", { name: he.login.devTitle });
  await form.getByLabel(he.login.devEmail).fill(email);
  if (host) await form.getByLabel(he.login.devHost).check();
  await form.getByRole("button", { name: he.login.devSubmit }).click();
  await expect(page).not.toHaveURL(/login/);
}

/** 10:00 to 12:00 Israel winter time, `days` days from now. */
function slot(days: number) {
  const day = new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);
  return { start: `${day}T08:00:00Z`, end: `${day}T10:00:00Z` };
}

async function createListing(request: APIRequestContext, host: Record<string, string>) {
  const res = await request.post("/api/marketplace/v1/listings", {
    headers: host,
    data: {
      ...DESTINATION,
      access_type: "gate_code",
      parking_right_type: "owned",
      rental_eligibility: "permitted",
      availability_windows: [1, 2].map((d) => ({
        start_at: slot(d).start,
        end_at: slot(d).end,
        package_type: "hourly",
        price: "11.00",
      })),
    },
  });
  expect(res.status(), await res.text()).toBe(201);
  return (await res.json()).id as string;
}

test("search: map destination returns lots from the real backend", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await signIn(page, mail("search"));
  await page.getByRole("button", { name: he.search.chooseDestinationOnMap }).click();
  await page.locator(".leaflet-container").click();
  await page.getByRole("button", { name: he.search.confirmMapLocation }).click();
  const response = page.waitForResponse((r) => r.url().includes("/search/v2"));
  await page.getByRole("button", { name: he.search.submit, exact: true }).click();
  expect((await response).status()).toBe(200);
  await expect(page.getByRole("heading", { name: he.search.topLotsHeading })).toBeVisible();
  // No origin was chosen, so no arrival time exists yet and private inventory is withheld.
  await expect(page.getByText(he.search.arrivalUnconfirmed)).toBeVisible();
  await page.getByRole("button", { name: he.search.useDepartureAsArrival }).click();
  await expect(page.getByRole("heading", { name: he.search.listingsHeading })).toBeVisible();
  expect(errors).toEqual([]);
});

test("saved locations and routines stay with their account across switching", async ({
  page,
  request,
}) => {
  const a = await apiToken(request, mail("a"));
  const saved = await request.post("/api/users/v1/saved-locations", {
    headers: a,
    data: { name: `place-${run}`, lat: DESTINATION.lat, lon: DESTINATION.lon },
  });
  expect(saved.ok(), await saved.text()).toBeTruthy();
  const routine = await request.post("/api/users/v1/routines", {
    headers: a,
    data: {
      label: `routine-${run}`,
      destination_lat: DESTINATION.lat,
      destination_lon: DESTINATION.lon,
      day_of_week: 2,
      departure_time: "08:30",
    },
  });
  expect(routine.ok(), await routine.text()).toBeTruthy();

  await signIn(page, mail("a"));
  await page.goto("/routines");
  await expect(page.getByText(`place-${run}`).first()).toBeVisible();
  await expect(page.getByText(`routine-${run}`).first()).toBeVisible();
  const profileMenu = page.getByLabel("תפריט פרופיל");
  if (await profileMenu.isVisible()) await profileMenu.click();
  await page.getByRole("menuitem", { name: he.nav.logout }).or(page.locator(".userbox").getByRole("button", { name: he.nav.logout })).filter({ visible: true }).first().click();
  await expect(page).toHaveURL(/login/);

  await signIn(page, mail("b"));
  await page.goto("/routines");
  await expect(page.getByRole("heading", { level: 1, name: he.routines.title })).toBeVisible();
  await page.waitForLoadState("networkidle");
  await expect(page.getByText(`place-${run}`)).toHaveCount(0);
  await expect(page.getByText(`routine-${run}`)).toHaveCount(0);
});

test("booking: quote, confirm and cancel through the UI", async ({ page, request }) => {
  const listing = await createListing(
    request,
    await apiToken(request, mail("host1"), ["driver", "host"]),
  );
  await signIn(page, mail("driver1"));
  const { start, end } = slot(1);
  await page.goto(`/book?listing=${listing}&start=${start}&end=${end}`);
  await page.getByRole("button", { name: he.booking.confirm, exact: true }).click();
  await expect(page.getByRole("heading", { name: he.booking.confirmed })).toBeVisible();
  await page.goto("/bookings");
  const item = page.getByTestId("booking-item");
  await expect(item).toHaveCount(1);
  await item.getByRole("button", { name: he.bookings.cancel }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: he.common.yes }).click();
  await expect(item).toContainText(he.booking.statusValues.cancelled);
});

test("host request: approved in the host UI (request created by API)", async ({
  page,
  request,
}) => {
  const host = await apiToken(request, mail("host2"), ["driver", "host"]);
  const listing = await createListing(request, host);
  const driver = await apiToken(request, mail("driver2"));
  const { start, end } = slot(2);
  const quote = await request.post("/api/marketplace/v1/quotes", {
    headers: driver,
    data: { listing_id: listing, start_at: start, end_at: end },
  });
  expect(quote.status(), await quote.text()).toBe(201);
  // The driver UI has no control that creates a request yet.
  const pending = await request.post("/api/marketplace/v1/bookings/requests", {
    headers: driver,
    data: { quote_id: (await quote.json()).id, idempotency_key: `req-${run}` },
  });
  expect(pending.status(), await pending.text()).toBe(201);

  await signIn(page, mail("host2"), true);
  await page.goto("/host");
  await page.getByRole("button", { name: he.host.requestApprove }).click();
  await expect(page.getByText(he.host.noRequests)).toBeVisible();
  const mine = await request.get("/api/marketplace/v1/bookings/mine", { headers: driver });
  expect((await mine.json())[0]).toMatchObject({ status: "confirmed", payment_status: "paid" });
});

test("assistant: without a model key the UI says it is unavailable", async ({ page }) => {
  await signIn(page, mail("chat"));
  await page.goto("/chat");
  await page.getByRole("textbox").fill("parking near Dizengoff");
  await page.getByRole("textbox").press("Enter");
  await expect(page.getByText(he.chat.unavailable)).toBeVisible({ timeout: 30_000 });
});

// The default disabled extraction provider exercises manual entry without external calls.
test("appeals: upload with extraction disabled never submits anything", async ({
  page,
}) => {
  const posts: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().includes("/api/appeals")) posts.push(r.url());
  });
  await signIn(page, mail("appeal"));
  await page.goto("/appeals");
  const png = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg==",
    "base64",
  );
  await page.locator('input[type="file"]').setInputFiles({
    name: "blank.png",
    mimeType: "image/png",
    buffer: png,
  });
  const upload = page.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().includes("/api/appeals"),
  );
  await page.locator('form button[type="submit"]').click();
  const status = (await upload).status();
  test.info().annotations.push({ type: "upload-status", description: String(status) });
  expect(status).toBeLessThan(500);
  await page.waitForLoadState("networkidle");
  expect(posts.filter((u) => /submit/.test(u))).toEqual([]);
});
