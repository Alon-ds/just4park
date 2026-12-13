import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import { heAppeals } from "../i18n/heAppeals";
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
  uploadEvidence: vi.fn(),
  getEvidence: vi.fn(),
  deleteEvidence: vi.fn(),
  createDraft: vi.fn(),
  editDraft: vi.fn(),
  reviseDraft: vi.fn(),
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
  grounds: [
    { key: "signage_unclear", label: "\u05d4\u05e9\u05d9\u05dc\u05d5\u05d8 \u05dc\u05d0 \u05d1\u05e8\u05d5\u05e8" },
    { key: "app_failure", label: "\u05ea\u05e7\u05dc\u05d4 \u05d1\u05ea\u05e9\u05dc\u05d5\u05dd \u05d1\u05d0\u05e4\u05dc\u05d9\u05e7\u05e6\u05d9\u05d4" },
  ],
  authorities: [{ key: "tel_aviv", label: "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1-\u05d9\u05e4\u05d5" }],
  drafting_provider: "deterministic",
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
  classification: { status: "classified", kind: "regular_parking_ticket", candidates: ["regular_parking_ticket"], normalized_authority: "tel_aviv", conflicts: [], evidence: [], provenance: "deterministic_rules", uncertain: false, supported: true, legal_procedure: null },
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
  responses: {},
  case_summary: "",
  review: { deadline: null, route: null, rules: [], questions: [], questionnaire: [], warnings: [], can_draft: false },
  draft: null,
  document: {
    content_type: "image/png",
    size_bytes: 10,
    uploaded_at: "2026-11-29T10:00:00Z",
    purge_after: "2027-02-27T10:00:00Z",
    deleted: false,
  },
  evidence_documents: [],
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
    body: "\u05dc\u05db\u05d1\u05d5\u05d3\n\u05d4\u05ea\u05d5\u05d1\u05e2 \u05d4\u05e2\u05d9\u05e8\u05d5\u05e0\u05d9",
    text_hash: HASH,
    citations: [{ id: "gen-signage", title: "\u05e9\u05d9\u05dc\u05d5\u05d8", source: "general.md", quote: "\u05d4\u05e1\u05d3\u05e8 \u05d7\u05e0\u05d9\u05d4 \u05de\u05d7\u05d9\u05d9\u05d1 \u05e8\u05e7 \u05db\u05e9\u05d4\u05d5\u05d0 \u05de\u05e1\u05d5\u05de\u05df." }],
    edited_by_user: false,
    approved: false,
    unfilled_placeholders: [],
    generation_metadata: { provider: "deterministic" },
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
  const view = render(<AppealsPage />);
  const row = await screen.findByTestId("appeal-row");
  await userEvent.click(within(row).getByRole("button", { name: t.open }));
  await screen.findByRole("navigation", { name: "שלבי הערעור" });
  return view;
}

describe("AppealsPage", () => {
  beforeEach(() => {
    Object.values(api).forEach((f) => f.mockReset());
    vi.unstubAllGlobals();
    sessionStorage.clear();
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
    expect(await screen.findByRole("heading", { name: "בדקנו את הדוח שלך" })).toBeInTheDocument();
    // Verify every displayed value immediately after upload, without manual entry.
    for (const [key, field] of Object.entries(extracted.fields)) {
      const wrapper = screen.getByTestId(`field-${key}`);
      const control = wrapper.querySelector("input, select");
      expect(control).not.toBeNull();
      expect(control).toHaveValue(field.value ?? "");
    }
    expect(api.updateFields).not.toHaveBeenCalled();
  });

  it("offers an explicit action to open the existing appeal after a duplicate upload", async () => {
    const id = "2e48af8f-c28f-446b-aef1-692efd8319f8";
    api.upload.mockRejectedValue({ isAxiosError: true, response: { data: { error: { code: "DUPLICATE_APPEAL", details: { existing_appeal_id: id } } } } });
    api.get.mockResolvedValue({ ...extracted, id });
    render(<AppealsPage />);
    const file = new File(["x"], "ticket.png", { type: "image/png" });
    await userEvent.upload(screen.getByLabelText(t.upload), file);
    await userEvent.click(screen.getByRole("button", { name: t.upload }));
    expect(api.get).not.toHaveBeenCalled();
    await userEvent.click(await screen.findByRole("button", { name: "המשך לבקשה הקיימת" }));
    expect(api.get).toHaveBeenCalledWith(id);
    expect(await screen.findByRole("heading", { name: "בדקנו את הדוח שלך" })).toBeInTheDocument();
  });

  it("shows field-specific validation errors returned by the API", async () => {
    await openWith(extracted);
    api.updateFields.mockRejectedValue({ isAxiosError: true, response: { data: { error: { code: "VALIDATION", message: "Request validation failed", details: { errors: [{ loc: ["body", "applicant_id_number"] }] } } } } });
    await userEvent.click(screen.getByRole("button", { name: t.confirmFields }));
    const idField = screen.getByTestId("field-applicant_id_number");
    expect(await within(idField).findByRole("alert")).toHaveTextContent("ביקורת תקינה");
    expect(within(idField).getByRole("textbox")).toHaveAttribute("aria-invalid", "true");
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
    expect(screen.getByTestId("field-ticket_number")).toHaveTextContent(t.fieldStatus.valid);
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

  it("offers to copy an explicit vehicle owner name without overwriting applicant details", async () => {
    const withOwner: Appeal = {
      ...extracted,
      fields: { ...extracted.fields, vehicle_owner_name: field("בעל הרכב") },
    };
    await openWith(withOwner);
    await userEvent.click(screen.getByText("עריכת פרטי הדוח ופרטי המבקש"));
    await userEvent.click(screen.getByLabelText("האם אתה בעל הרכב?"));
    expect(within(screen.getByTestId("field-applicant_full_name")).getByRole("textbox")).toHaveValue("בעל הרכב");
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

  it("renders the active questionnaire and saves answers for server side branching", async () => {
    const paidQuestionnaire: Appeal = {
      ...extracted,
      status: "confirmed",
      ground: "paid",
      facts: "פרטי התשלום",
      evidence: "אישור",
      review: {
        ...extracted.review,
        questions: [
          { key: "questionnaire:paid", text: "האם שולמה חניה?", blocking: true },
          { key: "questionnaire:payment_evidence", text: "האם יש קבלה?", blocking: true },
        ],
        questionnaire: [
          { key: "paid", label: "האם שולמה חניה?", input_type: "choice", options: ["yes", "no"], required: true, value: "" },
          { key: "payment_evidence", label: "האם יש קבלה?", input_type: "choice", options: ["yes", "no"], required: true, value: "" },
        ],
      },
    };
    await openWith(paidQuestionnaire);
    const response = { ...paidQuestionnaire, responses: { paid: "no", payment_evidence: "yes" } };
    api.updateAnswers.mockResolvedValue(response);
    await userEvent.selectOptions(
      within(screen.getByTestId("questionnaire-paid")).getByRole("combobox"),
      "no",
    );
    await userEvent.selectOptions(
      within(screen.getByTestId("questionnaire-payment_evidence")).getByRole("combobox"),
      "yes",
    );
    await userEvent.click(screen.getByLabelText("תקלה בתשלום באפליקציה"));
    await userEvent.click(screen.getByRole("button", { name: t.makeDraft }));
    expect(api.updateAnswers).toHaveBeenCalledWith("ap1", {
      ground: "paid",
      grounds: ["paid", "app_failure"],
      facts: "פרטי התשלום",
      evidence: "אישור",
      responses: { paid: "no", payment_evidence: "yes" },
    });
  });

  it("keeps evidence management out of the streamlined workflow", async () => {
    await openWith({ ...extracted, status: "confirmed" });
    expect(screen.queryByLabelText(heAppeals.uploadEvidence)).not.toBeInTheDocument();
    expect(api.deleteEvidence).not.toHaveBeenCalled();
  });

  it("lets a scooter appeal draft from facts without parking questions or a plate", async () => {
    const scooter: Appeal = {
      ...extracted,
      status: "confirmed",
      fields: {
        ...extracted.fields,
        violation_reason: field("רכיבה על קורקינט במדרכה"),
        vehicle_plate: field(null),
      },
      classification: {
        status: "classified", kind: "scooter_ticket", candidates: ["scooter_ticket"],
        normalized_authority: "tel_aviv", conflicts: [], evidence: [],
        provenance: "deterministic_rules", uncertain: false, supported: true, legal_procedure: null,
      },
      review: { ...extracted.review, can_draft: false, questionnaire: [] },
    };
    await openWith(scooter);
    expect(screen.queryByText("האם שולמה חניה?")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("תקלה בתשלום באפליקציה")).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("מה קרה בפועל?"), "ההבחנה בין שביל האופניים למעבר הולכי הרגל לא הייתה ברורה לי.");
    api.updateAnswers.mockResolvedValue({ ...scooter, review: { ...scooter.review, can_draft: true } });
    api.createDraft.mockResolvedValue({ ...scooter, status: "drafted", draft: drafted.draft });
    await userEvent.click(screen.getByRole("button", { name: t.makeDraft }));
    expect(api.updateAnswers).toHaveBeenCalledWith("ap1", expect.objectContaining({ grounds: [], evidence: "" }));
    expect(api.createDraft).toHaveBeenCalledOnce();
  });

  it("resolves legacy parking and inspector answers before scooter drafting and retries a failed draft", async () => {
    const legacy: Appeal = {
      ...extracted,
      status: "confirmed",
      fields: { ...extracted.fields, violation_reason: field("רכיבה על קורקינט במדרכה") },
      classification: {
        status: "classified", kind: "scooter_ticket", candidates: ["scooter_ticket"],
        normalized_authority: "tel_aviv", conflicts: [], evidence: [],
        provenance: "deterministic_rules", uncertain: false, supported: true, legal_procedure: null,
      },
      ground: "signage_unclear",
      grounds: ["signage_unclear", "inspector_conduct"],
      facts: "ההבחנה בין השבילים לא הייתה ברורה לי.",
      responses: { sign_visible: "yes", conduct_observed: "לא ראיתי" },
      review: { ...extracted.review, questions: [{ key: "ground:parking_only", text: "נימוק חניה ישן", blocking: true }] },
    };
    await openWith(legacy);
    expect(screen.getByText(/נימוקים ותשובות ישנים אינם מתאימים/)).toBeInTheDocument();
    const updated = { ...legacy, ground: "other", grounds: ["other"], responses: {}, review: { ...legacy.review, questions: [], can_draft: true } };
    api.updateAnswers.mockResolvedValue(updated);
    api.createDraft.mockRejectedValueOnce(new Error("synthetic failure")).mockResolvedValueOnce({ ...updated, status: "drafted", draft: drafted.draft });
    await userEvent.click(screen.getByRole("button", { name: t.makeDraft }));
    expect(api.updateAnswers).toHaveBeenCalledWith("ap1", expect.objectContaining({ grounds: [], responses: {}, evidence: "" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("התשובות נשמרו");
    expect(screen.getByDisplayValue("ההבחנה בין השבילים לא הייתה ברורה לי.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: t.makeDraft }));
    expect(api.createDraft).toHaveBeenCalledTimes(2);
    expect(await screen.findByRole("textbox", { name: t.stepDraft })).toBeInTheDocument();
  });

  it("saves the edited draft then approves its latest hash and opens step four", async () => {
    await openWith(drafted);
    const editedDraft = { ...drafted.draft!, id: "d2", version: 2, body: "נוסח מתוקן סינתטי לבדיקה בלבד.", text_hash: "b".repeat(64), edited_by_user: true };
    api.editDraft.mockResolvedValue({ ...drafted, draft: editedDraft });
    api.approve.mockResolvedValue({ ...drafted, status: "approved", draft: { ...editedDraft, approved: true } });
    const box = screen.getByRole("textbox", { name: t.stepDraft });
    await userEvent.clear(box);
    await userEvent.type(box, editedDraft.body);
    await userEvent.click(screen.getByRole("button", { name: t.approve }));
    expect(api.editDraft).toHaveBeenCalledWith("ap1", editedDraft.body);
    expect(api.approve).toHaveBeenCalledWith("ap1", "d2", "b".repeat(64));
    expect(await screen.findByTestId("approved-draft")).toHaveTextContent(editedDraft.body);
    expect(screen.getByRole("link", { name: /טופס ביטול דוח חניה/ })).toBeInTheDocument();
  });

  it("revises a grounded AI draft into a new unapproved version", async () => {
    const aiDraft = { ...drafted.draft!, generation_metadata: { provider: "bedrock" } };
    await openWith({ ...drafted, draft: aiDraft });
    const revision = { ...aiDraft, id: "d2", version: 2, body: "נוסח סינתטי משופר שנבדק מול העובדות המאושרות.", text_hash: "b".repeat(64), approved: false };
    api.reviseDraft.mockResolvedValue({ ...drafted, draft: revision });
    await userEvent.click(screen.getByRole("button", { name: "שפר ניסוח" }));
    expect(api.reviseDraft).toHaveBeenCalledWith("ap1", "improve", "d1", HASH);
    expect(await screen.findByRole("textbox", { name: t.stepDraft })).toHaveValue(revision.body);
    expect(screen.getByRole("button", { name: "סגנון משפטי רשמי" })).toBeInTheDocument();
  });

  it("restores unsaved text only within the same tab and draft version", async () => {
    const view = await openWith(drafted);
    const changed = "נוסח זמני סינתטי שנערך וטרם נשמר בשרת.";
    const box = screen.getByRole("textbox", { name: t.stepDraft });
    await userEvent.clear(box);
    await userEvent.type(box, changed);
    await waitFor(() => expect(sessionStorage.getItem("appeal-draft-ap1-d1")).toBe(changed));
    expect(localStorage.getItem("appeal-draft-ap1-d1")).toBeNull();
    view.unmount();
    await openWith(drafted);
    expect(screen.getByRole("textbox", { name: t.stepDraft })).toHaveValue(changed);
    expect(screen.getByText(/שינויים לא שמורים בשרת/)).toBeInTheDocument();
  });

  it("ranks a relevant parking ground without selecting it for the user", async () => {
    await openWith({ ...extracted, status: "confirmed", facts: "האפליקציה לא עבדה כאשר ניסיתי לשלם", ground: null, grounds: [] });
    const suggestion = screen.getByRole("checkbox", { name: "תקלה בתשלום באפליקציה" });
    expect(suggestion).toBeVisible();
    expect(suggestion).not.toBeChecked();
  });

  it("routes an approved scooter appeal to municipal enforcement without live autofill", async () => {
    await openWith({
      ...approved,
      classification: {
        status: "classified", kind: "scooter_ticket", candidates: ["scooter_ticket"],
        normalized_authority: "tel_aviv", conflicts: [], evidence: [],
        provenance: "deterministic_rules", uncertain: false, supported: true, legal_procedure: null,
      },
    });
    expect(screen.getByRole("link", { name: /טופס פניות בנושא דוחות עירוניים/ })).toHaveAttribute(
      "href", "https://www5.tel-aviv.gov.il/TlvFormCollection/TlvAgds/AgdshRequest/Default.aspx",
    );
    expect(screen.getByRole("button", { name: "פתח את אתר העירייה ללא מילוי אוטומטי" })).toBeEnabled();
  });

  it("opens a historical confirmed appeal without newer optional response fields", async () => {
    const historical = {
      ...extracted,
      status: "confirmed" as const,
      fields: Object.fromEntries(
        Object.entries(extracted.fields).map(([key, value]) => [
          key,
          Object.fromEntries(
            Object.entries(value).filter(([fieldName]) => fieldName !== "validation_status"),
          ),
        ]),
      ),
      review: { ...extracted.review, questionnaire: undefined },
      evidence_documents: undefined,
      classification: undefined,
      responses: undefined,
      case_summary: undefined,
    } as unknown as Appeal;

    await openWith(historical);
    await userEvent.click(within(screen.getByRole("navigation", { name: "שלבי הערעור" })).getByRole("button", { name: /פרטי הדוח/ }));
    await userEvent.click(screen.getByRole("button", { name: t.editTicket }));

    expect(screen.getByDisplayValue("12345678")).toBeInTheDocument();
    expect(screen.getByDisplayValue("250")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: heAppeals.supportingEvidence })).toBeNull();
    expect(screen.queryByLabelText(heAppeals.uploadEvidence)).toBeNull();
    expect(screen.getByTestId("field-ticket_number")).toHaveTextContent(t.fieldStatus.valid);
    await userEvent.click(within(screen.getByRole("navigation", { name: "שלבי הערעור" })).getByRole("button", { name: /נסיבות המקרה/ }));
    expect(screen.getByTestId("deadline-unknown")).toBeInTheDocument();
  });

  it("does not expose identity placeholders in the customer draft", async () => {
    await openWith(drafted);
    expect(screen.queryByTestId("placeholders")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: t.approve })).toBeEnabled();
    expect(screen.queryByTestId("deadline")).not.toBeInTheDocument();
    const box = screen.getByRole("textbox", { name: t.stepDraft });
    await userEvent.clear(box);
    await userEvent.type(box, "\u05dc\u05db\u05d1\u05d5\u05d3 \u05d9\u05e9\u05e8\u05d0\u05dc");
    api.editDraft.mockResolvedValue(approved);
    await userEvent.click(screen.getByRole("button", { name: t.saveDraft }));
    expect(api.editDraft).toHaveBeenCalledWith("ap1", "\u05dc\u05db\u05d1\u05d5\u05d3 \u05d9\u05e9\u05e8\u05d0\u05dc");
  });

  it("uses the configured provider only after the user triggers draft generation", async () => {
    api.meta.mockResolvedValue({ ...meta, drafting_provider: "bedrock" });
    const confirmedAppeal: Appeal = {
      ...extracted,
      status: "confirmed",
      ground: "signage_unclear",
      facts: "פרטי המקרה",
      review: { ...extracted.review, can_draft: true },
    };
    await openWith(confirmedAppeal);
    api.updateAnswers.mockResolvedValue(confirmedAppeal);
    api.createDraft.mockResolvedValue(drafted);
    await userEvent.click(screen.getByRole("button", { name: t.makeDraft }));
    expect(api.updateAnswers).toHaveBeenCalledWith("ap1", {
      ground: "signage_unclear",
      grounds: ["signage_unclear"],
      facts: "פרטי המקרה",
      evidence: "",
      responses: {},
    });
    expect(api.createDraft).toHaveBeenCalledWith("ap1", "bedrock");
    expect(await screen.findByText(t.draftDeterministic)).toBeInTheDocument();
  });

  it("saves current answers and shows blocking questions before requesting a draft", async () => {
    const confirmedAppeal: Appeal = {
      ...extracted,
      status: "confirmed",
      ground: "signage_unclear",
      facts: "",
      review: { ...extracted.review, can_draft: false },
    };
    await openWith(confirmedAppeal);
    const blocked = {
      ...confirmedAppeal,
      review: {
        ...confirmedAppeal.review,
        questions: [{ key: "facts", text: "מה קרה בפועל?", blocking: true }],
      },
    };
    api.updateAnswers.mockResolvedValue(blocked);

    await userEvent.click(screen.getByRole("button", { name: t.makeDraft }));

    expect(api.updateAnswers).toHaveBeenCalledOnce();
    expect(await within(screen.getByTestId("questions")).findByText("מה קרה בפועל?")).toBeInTheDocument();
    expect(api.createDraft).not.toHaveBeenCalled();
  });

  it("offers the Tel Aviv form and keeps manual confirmation behind explicit consent", async () => {
    const bridgeFetch = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ live_transfer_enabled: true }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ nonce: "one-time-test-nonce" }) })
      .mockResolvedValueOnce({ ok: true, status: 202, json: async () => ({ status: "browser_opening", filled_keys: [], unverified_keys: ["ticket_number"] }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ status: "authentication_required", filled_keys: [], unverified_keys: ["ticket_number"] }) });
    vi.stubGlobal("fetch", bridgeFetch);
    await openWith(approved);
    const prepare = screen.getByRole("button", { name: "פתח את אתר העירייה ומלא את הערעור" });
    expect(prepare).toBeDisabled();
    expect(screen.getByText(t.sendIntro)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /טופס ביטול דוח חניה בעיריית תל אביב-יפו/ })).toHaveAttribute(
      "href",
      "https://parking.tel-aviv.gov.il/ParkingReports?reportType=cancel",
    );
    expect(screen.queryByText(/pip install playwright/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: t.download })).not.toBeInTheDocument();
    await userEvent.click(screen.getByLabelText(t.consent));
    vi.stubGlobal("localStorage", { getItem: () => "test-token" });
    await waitFor(() => expect(prepare).toBeEnabled());
    api.get.mockResolvedValue({ ...approved, status: "pending_user_submit", autofill_target: "authority" });
    await userEvent.click(prepare);
    expect(bridgeFetch).toHaveBeenCalledWith("http://127.0.0.1:8765/launch", expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ nonce: "one-time-test-nonce", appeal_id: "ap1", text_hash: HASH, target: "authority", confirm: true, personal_confirmed: false, notice_type: null }),
    }));
    expect(api.autofill).not.toHaveBeenCalled();
    expect(await screen.findByText(/נדרשת הזדהות באתר העירייה. שדות שמולאו ואומתו בחלון העירייה: 0/)).toBeInTheDocument();

    const report = await screen.findByRole("button", { name: t.report });
    expect(report).toBeDisabled();
    await userEvent.type(screen.getByLabelText(t.confirmationNumber), "DEMO-123456");
    expect(report).toBeDisabled(); // still needs "I pressed send myself"
    await userEvent.click(screen.getByLabelText(t.reportConsent));
    api.markSubmitted.mockResolvedValue({
      ...approved,
      status: "submitted_by_user",
      autofill_target: "authority",
      submission_reference: "DEMO-123456",
    });
    await userEvent.click(report);
    expect(api.markSubmitted).toHaveBeenCalledWith("ap1", "DEMO-123456", expect.any(String));
    expect(await screen.findByTestId("submitted")).toHaveTextContent("DEMO-123456");
  });

  it("shows only verified field names after closing the municipal window", async () => {
    vi.stubGlobal("fetch", vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ live_transfer_enabled: true }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ nonce: "once" }) })
      .mockResolvedValueOnce({ ok: true, status: 202, json: async () => ({ status: "browser_opening" }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ status: "browser_closed", filled_keys: ["id_number"], unverified_keys: Array(12).fill("other") }) }));
    await openWith(approved);
    vi.stubGlobal("localStorage", { getItem: () => "test-token" });
    api.get.mockResolvedValue({ ...approved, status: "pending_user_submit" });
    await userEvent.click(screen.getByLabelText(t.consent));
    const button = screen.getByRole("button", { name: "פתח את אתר העירייה ומלא את הערעור" });
    await userEvent.click(button);
    expect(await screen.findByText(/חלון העירייה נסגר/)).toHaveTextContent("בחלון העירייה: 1");
    expect(screen.getByText("✓ מספר מזהה")).toBeVisible();
    expect(screen.queryByText(/להשלמה או לאימות: 12/)).toBeNull();
    expect(button).toBeEnabled();
  });

  it("explains when live municipal data transfer is disabled", async () => {
    vi.stubGlobal("fetch", vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ live_transfer_enabled: true }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ nonce: "test-nonce" }) })
      .mockResolvedValueOnce({ ok: false, json: async () => ({ error: "live_transfer_disabled" }) }));
    await openWith(approved);
    vi.stubGlobal("localStorage", { getItem: () => "test-token" });
    await userEvent.click(screen.getByLabelText(t.consent));
    const prepare = screen.getByRole("button", { name: "פתח את אתר העירייה ומלא את הערעור" });
    await waitFor(() => expect(prepare).toBeEnabled());
    await userEvent.click(prepare);
    expect(await screen.findByRole("alert")).toHaveTextContent("המילוי האוטומטי אינו פעיל כרגע");
    expect(api.get).toHaveBeenCalledOnce();
  });
});
