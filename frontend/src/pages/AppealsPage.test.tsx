import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { Appeal, AppealsMeta } from "../types";
import { AppealsPage } from "./AppealsPage";

const api = vi.hoisted(() => ({
  meta: vi.fn(),
  list: vi.fn(),
  get: vi.fn(),
  upload: vi.fn(),
  retryExtraction: vi.fn(),
  updateFields: vi.fn(),
  updateAnswers: vi.fn(),
  createDraft: vi.fn(),
  editDraft: vi.fn(),
  approve: vi.fn(),
  autofill: vi.fn(),
  markSubmitted: vi.fn(),
  cancel: vi.fn(),
  document: vi.fn(),
  deleteDocument: vi.fn(),
}));
vi.mock("../api/services", () => ({ appealsApi: api }));

const t = he.appeals;
const HASH = "a".repeat(64);

const meta: AppealsMeta = {
  grounds: [{ key: "signage_unclear", label: "\u05d4\u05e9\u05d9\u05dc\u05d5\u05d8 \u05dc\u05d0 \u05d1\u05e8\u05d5\u05e8" }],
  authorities: [{ key: "tel_aviv", label: "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1-\u05d9\u05e4\u05d5" }],
  disclaimer: "Just4Park \u05dc\u05d0 \u05e9\u05d5\u05dc\u05d7\u05ea \u05d0\u05ea \u05d4\u05d1\u05e7\u05e9\u05d4 \u05d1\u05e9\u05de\u05da.",
};

function field(value: string | null, confidence = 0.95, uncertain = false) {
  return {
    value,
    confidence,
    uncertain,
    problem: null,
    source: "extracted" as const,
    validation_status: value === null ? "missing" as const : uncertain ? "low_confidence" as const : "valid" as const,
  };
}

const extracted: Appeal = {
  id: "ap1",
  status: "extracted",
  fields: {
    ticket_number: field("12345678"),
    authority: field("tel_aviv"),
    violation_date: field("2026-11-20"),
    violation_time: field("17:28"),
    violation_reason: field("\u05d7\u05e0\u05d9\u05d4 \u05d1\u05d0\u05d3\u05d5\u05dd \u05dc\u05d1\u05df"),
    violation_code: field("\u05e1\u05e2\u05d9\u05e3 122 \u05d0. (\u05d1)", 0.8, true),
    vehicle_plate: field("12-345-67", 0.6, true),
    location: field(null, 0, true),
    amount: field("250"),
    inspector_note: field("\u05e0\u05e8\u05e9\u05de\u05d4 \u05d4\u05e2\u05e8\u05ea \u05e4\u05e7\u05d7", 0.7, true),
    payment_deadline: field("2027-01-31"),
  },
  ground: null,
  facts: null,
  evidence: null,
  review: { deadline: null, route: null, rules: [], questions: [], warnings: [], can_draft: false },
  draft: null,
  document: {
    content_type: "image/png",
    size_bytes: 10,
    uploaded_at: "2026-11-29T10:00:00Z",
    purge_after: "2027-02-27T10:00:00Z",
    deleted: false,
  },
  extraction_ok: true,
  autofill_target: null,
  autofill_sites: ["demo", "authority"],
  submission_reference: null,
  submitted_at: null,
  created_at: "2026-11-29T10:00:00Z",
  disclaimer: meta.disclaimer,
};

const extractionFailed: Appeal = {
  ...extracted,
  status: "uploaded",
  extraction_ok: false,
  fields: Object.fromEntries(
    Object.keys(extracted.fields).map((key) => [key, field(null, 0, true)]),
  ),
};

const drafted: Appeal = {
  ...extracted,
  status: "drafted",
  ground: "signage_unclear",
  facts: "\u05d4\u05ea\u05de\u05e8\u05d5\u05e8 \u05d4\u05d9\u05d4 \u05de\u05d5\u05e1\u05ea\u05e8",
  review: {
    ...extracted.review,
    deadline: null,
    warnings: ["לא ניתן לקבוע מועד הגשה לפי המידע המאומת הזמין."],
    can_draft: true,
  },
  draft: {
    id: "d1",
    version: 1,
    body: "\u05dc\u05db\u05d1\u05d5\u05d3\n\u05d4\u05ea\u05d5\u05d1\u05e2 \u05d4\u05e2\u05d9\u05e8\u05d5\u05e0\u05d9\n[\u05e9\u05dd \u05de\u05dc\u05d0]",
    text_hash: HASH,
    citations: [{ id: "gen-signage", title: "\u05e9\u05d9\u05dc\u05d5\u05d8", source: "general.md", quote: "\u05d4\u05e1\u05d3\u05e8 \u05d7\u05e0\u05d9\u05d4 \u05de\u05d7\u05d9\u05d9\u05d1 \u05e8\u05e7 \u05db\u05e9\u05d4\u05d5\u05d0 \u05de\u05e1\u05d5\u05de\u05df." }],
    edited_by_user: false,
    approved: false,
    unfilled_placeholders: ["[\u05e9\u05dd \u05de\u05dc\u05d0]"],
  },
};

const approved: Appeal = {
  ...drafted,
  status: "approved",
  draft: { ...drafted.draft!, body: "\u05dc\u05db\u05d1\u05d5\u05d3\n\u05d9\u05e9\u05e8\u05d0\u05dc \u05d9\u05e9\u05e8\u05d0\u05dc\u05d9", approved: true, unfilled_placeholders: [] },
};

async function openWith(appeal: Appeal) {
  api.list.mockResolvedValue([
    {
      id: appeal.id,
      status: appeal.status,
      ticket_number: "12345678",
      authority: "tel_aviv",
      violation_date: "2026-11-20",
      created_at: appeal.created_at,
      submission_reference: null,
    },
  ]);
  api.get.mockResolvedValue(appeal);
  render(<AppealsPage />);
  const row = await screen.findByTestId("appeal-row");
  await userEvent.click(within(row).getByRole("button", { name: t.open }));
  await screen.findByText(t.stepFields);
}

describe("AppealsPage", () => {
  beforeEach(() => {
    Object.values(api).forEach((f) => f.mockReset());
    api.meta.mockResolvedValue(meta);
    api.list.mockResolvedValue([]);
    vi.spyOn(window, "confirm").mockReturnValue(true);
  });

  it("shows the no-auto-submit disclaimer and uploads a ticket", async () => {
    api.upload.mockResolvedValue(extracted);
    render(<AppealsPage />);
    expect(await screen.findByRole("note")).toHaveTextContent("\u05dc\u05d0 \u05e9\u05d5\u05dc\u05d7\u05ea \u05d0\u05ea \u05d4\u05d1\u05e7\u05e9\u05d4");
    const file = new File(["x"], "ticket.png", { type: "image/png" });
    await userEvent.upload(screen.getByLabelText(t.upload), file);
    await userEvent.click(screen.getByRole("button", { name: t.upload }));
    expect(api.upload).toHaveBeenCalledWith(file, expect.any(Function));
    expect(await screen.findByText(t.stepFields)).toBeInTheDocument();
    // Verify every displayed value immediately after upload, without manual entry.
    for (const [key, field] of Object.entries(extracted.fields)) {
      const wrapper = screen.getByTestId(`field-${key}`);
      const control = wrapper.querySelector("input, select");
      expect(control).not.toBeNull();
      expect(control).toHaveValue(field.value ?? "");
    }
    expect(api.updateFields).not.toHaveBeenCalled();
  });

  it("retries extraction from the stored document", async () => {
    await openWith(extractionFailed);
    api.retryExtraction.mockResolvedValue(extracted);
    await userEvent.click(
      screen.getByRole("button", {
        name: "\u05e0\u05e1\u05d4 \u05dc\u05e7\u05e8\u05d5\u05d0 \u05d0\u05ea \u05d4\u05d3\u05d5\u05d7 \u05e9\u05d5\u05d1",
      }),
    );
    expect(api.retryExtraction).toHaveBeenCalledWith("ap1");
    expect(await screen.findByDisplayValue("12345678")).toBeInTheDocument();
  });

  it("syncs retry fields with the same status without replacing local edits", async () => {
    await openWith(extractionFailed);
    const ticketInput = within(screen.getByTestId("field-ticket_number")).getByRole("textbox");
    await userEvent.type(ticketInput, "00999999");
    api.retryExtraction.mockResolvedValue(extracted);
    await userEvent.click(screen.getByRole("button", { name: t.retryExtraction }));
    expect(await screen.findByDisplayValue("00999999")).toBeInTheDocument();
    expect(await screen.findByDisplayValue("2026-11-20")).toBeInTheDocument();
  });

  it("marks uncertain fields and sends the corrected values", async () => {
    await openWith(extracted);
    expect(within(screen.getByTestId("field-vehicle_plate")).getByText(t.uncertain)).toBeInTheDocument();
    expect(within(screen.getByTestId("field-ticket_number")).queryByText(t.uncertain)).toBeNull();
    expect(screen.getByTestId("field-ticket_number")).toHaveTextContent("95%");
    expect(screen.getByTestId("field-violation_time")).toBeInTheDocument();
    expect(screen.getByTestId("field-violation_code")).toHaveTextContent(t.uncertain);
    expect(screen.getByTestId("field-inspector_note")).toHaveTextContent(t.uncertain);
    expect(screen.getByTestId("field-payment_deadline")).toBeInTheDocument();
    const plate = within(screen.getByTestId("field-vehicle_plate")).getByRole("textbox");
    await userEvent.clear(plate);
    await userEvent.type(plate, "1234567");
    api.updateFields.mockResolvedValue({ ...extracted, status: "confirmed" });
    await userEvent.click(screen.getByRole("button", { name: t.confirmFields }));
    expect(api.updateFields).toHaveBeenCalledWith(
      "ap1",
      expect.objectContaining({
        ticket_number: "12345678",
        violation_time: "17:28",
        violation_code: "\u05e1\u05e2\u05d9\u05e3 122 \u05d0. (\u05d1)",
        vehicle_plate: "1234567",
        location: null,
        inspector_note: "\u05e0\u05e8\u05e9\u05de\u05d4 \u05d4\u05e2\u05e8\u05ea \u05e4\u05e7\u05d7",
        payment_deadline: "2027-01-31",
      }),
    );
  });

  it("offers only Tel Aviv and explains location based authority inference", async () => {
    const inferred = {
      ...extracted,
      fields: {
        ...extracted.fields,
        authority: {
          value: "tel_aviv",
          confidence: null,
          uncertain: true,
          problem: null,
          source: "inferred_location" as const,
          validation_status: "inferred" as const,
        },
      },
    };
    await openWith(inferred);
    const authorityField = screen.getByTestId("field-authority");
    expect(authorityField).toHaveTextContent(t.inferredLocation);
    expect(authorityField).not.toHaveTextContent(/\d+%/);
    const options = within(authorityField).getAllByRole("option");
    expect(options.map((option) => (option as HTMLOptionElement).value)).toEqual(["", "tel_aviv"]);
  });

  it("blocks approval while placeholders remain", async () => {
    await openWith(drafted);
    expect(screen.getByTestId("placeholders")).toHaveTextContent("[\u05e9\u05dd \u05de\u05dc\u05d0]");
    expect(screen.getByRole("button", { name: t.approve })).toBeDisabled();
    expect(screen.queryByTestId("deadline")).not.toBeInTheDocument();
    expect(screen.getByTestId("deadline-unknown")).toHaveTextContent(/לא ניתן לקבוע מועד הגשה/);
    const box = screen.getByRole("textbox", { name: t.stepDraft });
    await userEvent.clear(box);
    await userEvent.type(box, "\u05dc\u05db\u05d1\u05d5\u05d3 \u05d9\u05e9\u05e8\u05d0\u05dc");
    api.editDraft.mockResolvedValue(approved);
    await userEvent.click(screen.getByRole("button", { name: t.saveDraft }));
    expect(api.editDraft).toHaveBeenCalledWith("ap1", "\u05dc\u05db\u05d1\u05d5\u05d3 \u05d9\u05e9\u05e8\u05d0\u05dc");
  });

  it("needs explicit consent before preparing the autofill, then the user reports the send", async () => {
    await openWith(approved);
    const prepare = screen.getByRole("button", { name: t.download });
    expect(prepare).toBeDisabled();
    expect(screen.getByText(t.sendIntro)).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText(t.consent));
    api.autofill.mockResolvedValue({ version: 1, never_submit: true, fields: [] });
    api.get.mockResolvedValue({ ...approved, status: "pending_user_submit", autofill_target: "demo" });
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    await userEvent.click(prepare);
    expect(api.autofill).toHaveBeenCalledWith("ap1", {
      text_hash: HASH,
      target: "demo",
      confirm: true,
      full_name: undefined,
      id_number: undefined,
    });

    const report = await screen.findByRole("button", { name: t.report });
    expect(report).toBeDisabled();
    await userEvent.type(screen.getByLabelText(t.confirmationNumber), "DEMO-123456");
    expect(report).toBeDisabled(); // still needs "I pressed send myself"
    await userEvent.click(screen.getByLabelText(t.reportConsent));
    api.markSubmitted.mockResolvedValue({
      ...approved,
      status: "submitted_by_user",
      autofill_target: "demo",
      submission_reference: "DEMO-123456",
    });
    await userEvent.click(report);
    expect(api.markSubmitted).toHaveBeenCalledWith("ap1", "DEMO-123456", expect.any(String));
    expect(await screen.findByTestId("submitted")).toHaveTextContent("DEMO-123456");
  });
});
