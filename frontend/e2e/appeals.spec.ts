import { expect, test, type Page, type TestInfo } from "@playwright/test";
import { mkdir, readFile } from "node:fs/promises";
import path from "node:path";
import { he } from "../src/i18n/he";

const appeals = he.appeals;
const id = "e2e-appeal-synthetic-01";
const hash = "a".repeat(64);
const unknownDeadlineWarning = "לא ניתן לקבוע מועד הגשה לפי המידע המאומת הזמין.";


async function screenshot(page: Page, name: string) {
  const screenshotDir = path.join(test.info().outputDir, "screenshots");
  await mkdir(screenshotDir, { recursive: true });
  await page.screenshot({ path: path.join(screenshotDir, name), fullPage: true });
}
const meta = {
  grounds: [{ key: "signage_unclear", label: "השילוט לא ברור" }],
  authorities: [{ key: "tel_aviv", label: "עיריית תל אביב-יפו" }],
  disclaimer: "Just4Park does not submit appeals. Synthetic browser test.",
};
const values = {
  ticket_number: "0000123456",
  authority: "tel_aviv",
  violation_date: "2026-11-20",
  violation_time: "07:05",
  violation_reason: "חניה באזור אסור",
  violation_code: "סעיף 122 ב",
  vehicle_plate: "99-00000-00",
  location: "",
  amount: "250",
  inspector_note: null,
  payment_deadline: null,
};
const fields = (empty = false) => Object.fromEntries(Object.entries(values).map(([key, value]) => [key, {
  value: empty ? null : value, confidence: empty || !value ? 0 : 0.92,
  uncertain: empty || !value, problem: empty || !value ? "missing" : null, source: "extracted",
}]));
const summary = () => ({ id, status: "drafted", ticket_number: values.ticket_number,
  authority: values.authority, violation_date: values.violation_date,
  created_at: "2026-12-09T10:00:00Z", submission_reference: null });
const appeal = (status: string, extractionOk: boolean) => ({
  classification: { status: "classified", kind: "regular_parking_ticket", candidates: ["regular_parking_ticket"], normalized_authority: "tel_aviv", conflicts: [], evidence: [], provenance: "deterministic_rules", uncertain: false, supported: true, legal_procedure: null },
  id, status, fields: fields(!extractionOk), ground: status === "drafted" ? "signage_unclear" : null,
  facts: status === "drafted" ? "התמרור היה מוסתר" : null,
  evidence: null,
  responses: {},
  case_summary: "",
  review: { deadline: null, route: null, rules: [], questions: [], questionnaire: [], warnings: [unknownDeadlineWarning], can_draft: status !== "extracted" },
  draft: ["drafted", "approved", "pending_user_submit"].includes(status) ? { id: "draft-e2e", version: 1, body: "טיוטה סינתטית לבדיקה בלבד. אין בה מועד הגשה מחושב.",
    text_hash: hash, citations: [], edited_by_user: false, approved: ["approved", "pending_user_submit"].includes(status), unfilled_placeholders: [] } : null,
  document: { content_type: "image/png", size_bytes: 512, uploaded_at: "2026-12-09T10:00:00Z",
    purge_after: "2027-03-09T10:00:00Z", deleted: false },
  evidence_documents: [],
  extraction_ok: extractionOk, autofill_target: null, autofill_sites: ["authority"],
  submission_reference: null, submitted_at: null, created_at: "2026-12-09T10:00:00Z",
  disclaimer: meta.disclaimer,
});

async function installApiMock(page: Page, options: { failExtraction?: boolean; legacyResponse?: boolean; approvedResponse?: boolean; scooterResponse?: boolean } = {}) {
  const draftRequests: string[] = [];
  let current = options.legacyResponse
    ? appeal("confirmed", true)
    : options.approvedResponse ? appeal("approved", true) : options.failExtraction ? appeal("uploaded", false) : appeal("extracted", true);
  if (options.scooterResponse) {
    current = appeal("approved", true);
    current.fields.violation_reason.value = "רכיבה על קורקינט במדרכה";
    current.fields.vehicle_plate.value = null;
    current.classification = {
      status: "classified", kind: "scooter_ticket", candidates: ["scooter_ticket"],
      normalized_authority: "tel_aviv", conflicts: [], evidence: [],
      provenance: "deterministic_rules", uncertain: false, supported: true, legal_procedure: null,
    };
    current.autofill_sites = ["municipal"];
    current.ground = "other";
    current.facts = "ההבחנה בין שביל האופניים למעבר הולכי הרגל לא הייתה ברורה לי.";
  }
  if (options.legacyResponse) {
    delete current.responses;
    delete current.case_summary;
    delete current.review.questionnaire;
    delete current.evidence_documents;
    for (const field of Object.values(current.fields)) delete field.validation_status;
  }
  const apiErrors: string[] = [];
  await page.route("**/api/users/auth/me", (route) => route.fulfill({ json: { id: "e2e-user", email: "e2e@example.test", roles: ["driver"] } }));
  await page.route("**/api/appeals/v1/appeals/meta", (route) => route.fulfill({ json: meta }));
  await page.route("**/api/appeals/v1/appeals", async (route) => {
    if (route.request().method() === "GET") {
      return route.fulfill({ json: current ? [summary()] : [] });
    }
    if (route.request().method() === "POST") {
      await new Promise((resolve) => setTimeout(resolve, 250));
      return route.fulfill({ status: 201, json: current });
    }
    return route.fulfill({ status: 405, json: { detail: "Unexpected method" } });
  });
  await page.route(`**/api/appeals/v1/appeals/${id}**`, async (route) => {
    const request = route.request();
    const method = request.method();
    const url = new URL(request.url());
    if (method === "GET") return route.fulfill({ json: current });
    if (method === "PUT" && url.pathname.endsWith("/fields")) {
      const body = request.postDataJSON();
      Object.assign(values, body);
      current = appeal("confirmed", true);
      return route.fulfill({ json: current });
    }
    if (method === "PUT" && url.pathname.endsWith("/answers")) {
      draftRequests.push("answers");
      current = appeal("confirmed", true);
      current.ground = request.postDataJSON().ground;
      current.facts = request.postDataJSON().facts;
      current.review.can_draft = true;
      return route.fulfill({ json: current });
    }
    if (method === "POST" && url.pathname.endsWith("/drafts")) {
      draftRequests.push("drafts");
      current = appeal("drafted", true);
      return route.fulfill({ json: current });
    }
    apiErrors.push(`${method} ${url.pathname}`);
    return route.fulfill({ status: 404, json: { detail: "Unexpected Appeals request" } });
  });
  await page.addInitScript(() => localStorage.setItem("j4p_token", "e2e-token"));
  return { apiErrors, draftRequests };
}

async function captureBrowserErrors(page: Page, testInfo: TestInfo) {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  return async () => {
    await testInfo.attach("appeals-browser-errors.json", { body: JSON.stringify(errors, null, 2), contentType: "application/json" });
    return errors;
  };
}

test("Appeals mock workflow uploads, corrects, confirms, saves, refreshes and shows unknown deadline", async ({ page }, testInfo) => {
  const browserErrors = await captureBrowserErrors(page, testInfo);
  const { apiErrors, draftRequests } = await installApiMock(page);
  await page.goto("/appeals");
  await expect(page.getByRole("heading", { name: appeals.title })).toBeVisible();
  const fixturePath = path.resolve("../benchmarks/appeals/synthetic_v1/documents/ticket-02.png");
  const bytes = await readFile(fixturePath);
  await page.getByLabel(appeals.upload).setInputFiles({ name: "synthetic-ticket.png", mimeType: "image/png", buffer: bytes });
  await page.locator("form button[type='submit']").first().click();
  await expect(page.locator("progress")).toBeVisible();
  await expect(page.getByRole("heading", { name: "בדקנו את הדוח שלך" })).toBeVisible();
  await expect(page.getByTestId("field-ticket_number").locator("input")).toHaveValue("0000123456");
  await page.setViewportSize({ width: 1440, height: 900 });
  await screenshot(page, "01-ticket-1440.png");
  await page.getByText("עריכת פרטי הדוח ופרטי המבקש").click();
  await screenshot(page, "01b-applicant-1440.png");

  await page.getByTestId("field-vehicle_plate").locator("input").fill("12-345-67");
  await page.getByTestId("field-location").locator("input").fill("רחוב דיזנגוף 10, תל אביב");
  await page.getByRole("button", { name: appeals.confirmFields }).click();
  await expect(page.getByTestId("deadline-unknown")).toContainText("לא ניתן לקבוע מועד הגשה");
  await expect(page.getByText(unknownDeadlineWarning, { exact: true })).toHaveCount(0);
  await page.setViewportSize({ width: 1280, height: 800 });
  await screenshot(page, "02-circumstances-1280.png");

  await page.getByRole("checkbox", { name: "השילוט לא ברור" }).check();
  await page.getByLabel(appeals.facts).fill("התמרור היה מוסתר בעת החניה.");
  await page.getByRole("button", { name: appeals.makeDraft }).click();
  await expect(page.getByLabel(appeals.stepDraft)).toContainText("טיוטה סינתטית");
  expect(draftRequests).toEqual(["answers", "drafts"]);
  await expect(page.getByLabel(appeals.stepDraft)).not.toContainText("90");
  await screenshot(page, "03-draft-1280.png");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await screenshot(page, "04-draft-mobile-390.png");
  await page.screenshot({ path: testInfo.outputPath("appeals-workflow-saved.png"), fullPage: true });

  await page.reload();
  await expect(page.getByTestId("appeal-row")).toContainText("0000123456");
  await page.getByRole("button", { name: appeals.open }).click();
  await page.getByRole("navigation", { name: "שלבי הערעור" }).getByRole("button", { name: /פרטי הדוח/ }).click();
  await page.getByRole("button", { name: appeals.editTicket }).click();
  await expect(page.getByTestId("field-vehicle_plate").locator("input")).toHaveValue("12-345-67");
  await expect(page.getByTestId("field-location").locator("input")).toHaveValue("רחוב דיזנגוף 10, תל אביב");
  await page.getByRole("navigation", { name: "שלבי הערעור" }).getByRole("button", { name: /נוסח הערעור/ }).click();
  await expect(page.getByLabel(appeals.stepDraft)).toContainText("טיוטה סינתטית");
  await page.getByRole("navigation", { name: "שלבי הערעור" }).getByRole("button", { name: /נסיבות המקרה/ }).click();
  await expect(page.getByTestId("deadline-unknown")).toBeVisible();
  await expect(apiErrors).toEqual([]);
  expect(await browserErrors()).toEqual([]);
});

test("Appeals shows the approved submission step and launches only through the local bridge", async ({ page }) => {
  await installApiMock(page, { approvedResponse: true });
  const cors = { "Access-Control-Allow-Origin": new URL(process.env.PLAYWRIGHT_BASE_URL || "http://localhost:5173").origin, "Access-Control-Allow-Methods": "POST", "Access-Control-Allow-Headers": "Authorization, Content-Type" };
  await page.route("http://127.0.0.1:8765/health", route => route.fulfill({ headers: cors, json: { live_transfer_enabled: true } }));
  await page.route("http://127.0.0.1:8765/status", route => route.fulfill({ headers: cors, json: { status: "authentication_required", filled_keys: [], unverified_keys: ["letter"] } }));
  await page.route("http://127.0.0.1:8765/challenge", (route) => {
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    return route.fulfill({ headers: cors, json: { nonce: "synthetic-nonce" } });
  });
  let launches = 0;
  await page.route("http://127.0.0.1:8765/launch", (route) => {
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    launches += 1;
    expect(route.request().postDataJSON()).toMatchObject({ appeal_id: id, text_hash: hash, nonce: "synthetic-nonce" });
    return route.fulfill({ status: 202, headers: cors, json: { status: "browser_opening" } });
  });
  await page.goto("/appeals");
  await page.getByRole("button", { name: appeals.open }).click();
  await expect(page.getByText(appeals.stepSend)).toBeVisible();
  await screenshot(page, "05-submission-1440.png");
  await page.getByLabel(appeals.consent).check();
  await page.getByRole("button", { name: "פתח את אתר העירייה ומלא את הערעור" }).click();
  await expect.poll(() => launches).toBe(1);
});

test("Scooter appeal requires a verified notice type and consent", async ({ page }) => {
  await installApiMock(page, { scooterResponse: true });
  await page.route("http://127.0.0.1:8765/health", route => route.fulfill({ headers: { "Access-Control-Allow-Origin": "*" }, json: {live_transfer_enabled:true} }));
  await page.goto("/appeals");
  await page.getByRole("button", { name: appeals.open }).click();
  await expect(page.getByRole("link", { name: /טופס פניות בנושא דוחות עירוניים/ })).toHaveAttribute(
    "href", "https://www5.tel-aviv.gov.il/TlvFormCollection/TlvAgds/AgdshRequest/Default.aspx",
  );
  const launch = page.getByRole("button",{name:"פתח את אתר העירייה ומלא את הערעור"});
  await page.getByLabel(appeals.consent).check();
  await expect(launch).toBeDisabled();
  await page.getByRole("combobox").selectOption("fine_decision");
  await expect(launch).toBeDisabled();
  await page.getByLabel(appeals.consent).check();
  await expect(launch).toBeEnabled();
  await screenshot(page, "06-scooter-route-1440.png");
  await page.getByRole("navigation", { name: "שלבי הערעור" }).getByRole("button", { name: /נסיבות המקרה/ }).click();
  await expect(page.getByText("תקלה בתשלום באפליקציה")).toHaveCount(0);
  await screenshot(page, "07-scooter-circumstances-1440.png");
});

test("Appeals displays failed extraction and still supports manual entry", async ({ page }) => {
  await installApiMock(page, { failExtraction: true });
  await page.goto("/appeals");
  const fixturePath = path.resolve("../benchmarks/appeals/synthetic_v1/documents/ticket-04.png");
  await page.getByLabel(appeals.upload).setInputFiles(fixturePath);
  await page.locator("form button[type='submit']").first().click();
  await expect(page.getByText(appeals.extractionFailed)).toBeVisible();
  await expect(page.getByRole("button", { name: appeals.retryExtraction })).toBeVisible();
  await expect(page.getByTestId("field-ticket_number").locator("input")).toHaveValue("");
});

test("Appeals opens a historical confirmed appeal without optional fields", async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await installApiMock(page, { legacyResponse: true });
  await page.goto("/appeals");
  await page.getByRole("button", { name: appeals.open }).click();
  await page.getByRole("navigation", { name: "שלבי הערעור" }).getByRole("button", { name: /פרטי הדוח/ }).click();
  await page.getByRole("button", { name: appeals.editTicket }).click();
  await expect(page.getByTestId("field-ticket_number").locator("input")).toHaveValue("0000123456");
  await expect(page.getByTestId("field-authority").locator("select")).toHaveValue("tel_aviv");
  await page.getByRole("navigation", { name: "שלבי הערעור" }).getByRole("button", { name: /נסיבות המקרה/ }).click();
  await expect(page.getByTestId("deadline-unknown")).toBeVisible();
  await expect(page.getByLabel(appeals.upload)).toHaveCount(0);
  await expect(page.getByLabel("העלה מסמך תומך")).toHaveCount(0);
  expect(errors).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath("appeals-historical-confirmed.png"), fullPage: true });
});
