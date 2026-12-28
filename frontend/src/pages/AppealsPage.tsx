import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import axios from "axios";
import { errorMessage, getToken } from "../api/client";
import { appealsApi } from "../api/services";
import { he } from "../i18n/he";
import { heAppeals } from "../i18n/heAppeals";
import type { Appeal, AppealsMeta, AppealSummary } from "../types";

/** Hebrew texts of the appeals page. */
const t = he.appeals;
/** The ticket fields in the order they are shown. */
const FIELD_ORDER = [
  "ticket_number",
  "authority",
  "violation_date",
  "violation_time",
  "violation_reason",
  "violation_code",
  "vehicle_plate",
  "location",
  "amount",
  "inspector_note",
  "payment_deadline",
] as const;
/** Ticket fields that must have a value before the user can continue. */
const REQUIRED = new Set(["ticket_number", "authority", "violation_date", "violation_reason"]);
/** Fields that scooter tickets do not need. */
const SCOOTER_OPTIONAL = new Set(["vehicle_plate", "inspector_note"]);
/** An extracted ticket field: its value, whether the extraction was unsure, and where it came from. */
type FieldLike = { value?: string | null; uncertain?: boolean; validation_status?: string; source?: string } | undefined;
/**
 * Status shown for a ticket field: missing, not applicable (scooter), confirmed by the user,
 * low confidence, or the validation status from the server.
 */
export function fieldDisplayStatus(key: string, f: FieldLike, value: string, kind?: string | null): string {
  if (!value) return kind === "scooter_ticket" && SCOOTER_OPTIONAL.has(key) ? "not_applicable" : "missing";
  if (f?.source === "user") return "user_confirmed";
  const status = f?.validation_status ?? (f?.uncertain ? "low_confidence" : "valid");
  return f?.uncertain && status === "valid" ? "low_confidence" : status;
}
/** The applicant's details (field key and Hebrew label) asked for in the form. */
const APPLICANT_FIELDS = [
  ["applicant_full_name", "שם מלא"],
  ["applicant_id_number", "מספר תעודת זהות"],
  ["applicant_address", "כתובת"],
  ["applicant_phone", "טלפון"],
  ["applicant_email", "דואר אלקטרוני"],
  ["vehicle_owner_name", "שם בעל הרכב כפי שמופיע בדוח"],
] as const;
/** Largest ticket or evidence file allowed (10 MB). */
const MAX_FILE_SIZE = 10 * 1024 * 1024;
/** Grounds that can apply to a ticket that is not a regular parking ticket. */
const NON_PARKING_GROUNDS = new Set(["not_committed", "markings_conflict", "details_error", "officer_instruction", "inspector_conduct", "media_evidence", "exceptional", "other"]);
/** Grounds that apply only to a regular parking ticket. */
const PARKING_ONLY_GROUNDS = new Set(["paid", "permit", "breakdown", "app_failure", "replacement_vehicle", "special_entitlement", "signage_unclear", "emergency"]);

/** Removes HTML tags and markdown marks from draft text, leaving plain text. */
function cleanDraftText(value: string): string {
  return value
    .replace(/<[^>]*>/g, "")
    .replace(/\*\*(.*?)\*\*/gs, "$1")
    .replace(/__(.*?)__/gs, "$1")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/^\s*[-*+]\s+/gm, "")
    .replace(/^\s*#{1,6}\s+/gm, "")
    .trim();
}

/** The new draft with the words that were not in the previous draft highlighted. */
function highlightedDraft(previous: string, current: string): ReactNode[] {
  const before: string[] = previous.match(/\s+|[^\s]+/g) ?? [];
  const after: string[] = current.match(/\s+|[^\s]+/g) ?? [];
  const common = new Set(before.filter((token) => after.includes(token)));
  return after.map((token, index) => common.has(token)
    ? <span key={`${token}-${index}`}>{token}</span>
    : <strong key={`${token}-${index}`}>{token}</strong>);
}

/** Keeps only the grounds that fit the ticket type (a parking ticket allows all of them). */
function relevantGroundKeys(keys: string[], isParking: boolean): string[] {
  if (isParking) return keys;
  if (keys.some((key) => PARKING_ONLY_GROUNDS.has(key))) return [];
  return keys.filter((key) => NON_PARKING_GROUNDS.has(key));
}

/** Patterns that suggest a ground when found in the user's words or the ticket text. */
const GROUND_CUES: [string, RegExp][] = [
  ["paid", /שילמתי|תשלום חניה|חניה בתשלום|paid parking/i],
  ["permit", /תו חניה|תו אזורי|permit/i],
  ["signage_unclear", /תמרור|שילוט|שלט חניה|signage/i],
  ["markings_conflict", /סימון|סומנה|שביל אופניים|מעבר הולכי רגל|marking/i],
  ["details_error", /פרטי הדוח|מספר רכב שגוי|תאריך שגוי|wrong plate/i],
  ["breakdown", /תקלה ברכב|הרכב התקלקל|גרר|breakdown/i],
  ["app_failure", /תקלה באפליקציה|האפליקציה לא עבדה|app failure/i],
  ["replacement_vehicle", /רכב חלופי|רכב שכור|rental car/i],
  ["officer_instruction", /הנחיית פקח|הורה לי|נאמר לי על ידי פקח/i],
  ["inspector_conduct", /התנהלות הפקח|הפקח התנהג|inspector conduct/i],
  ["media_evidence", /צילום|סרטון|תיעוד חזותי|video evidence/i],
  ["emergency", /מקרה חירום|חירום רפואי|emergency/i],
  ["exceptional", /נסיבות חריגות|מצב אישי חריג|exceptional circumstances/i],
];

/** Up to three suggested grounds, ranked by how well they match the facts and the ticket; defaults are added when few match. */
function suggestedGroundKeys(appeal: Appeal, facts: string, isParking: boolean): string[] {
  const context = [appeal.fields.violation_reason?.value, appeal.fields.violation_code?.value].filter(Boolean).join(" ");
  const allowed = (key: string) => isParking || NON_PARKING_GROUNDS.has(key);
  const ranked = GROUND_CUES.flatMap(([key, pattern]) => {
    if (!allowed(key)) return [];
    const score = (pattern.test(facts) ? 2 : 0) + (pattern.test(context) ? 1 : 0);
    return score ? [{ key, score }] : [];
  }).sort((a, b) => b.score - a.score).map(({ key }) => key);
  const fallback = isParking ? ["signage_unclear", "details_error", "other"] : ["not_committed", "markings_conflict", "other"];
  return [...new Set([...ranked, ...fallback])].slice(0, 3);
}

/** A unique key for an action, so a retry is not applied twice. */
function newKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `k-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

/** Formats an ISO date as dd/mm/yyyy. */
function formatDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${y}`;
}

/** Hebrew hint about which municipal procedure probably fits, based on the ticket date and amount; the user must verify it. */
function municipalProcedureHint(appeal: Appeal): string {
  const date = appeal.fields.violation_date?.value;
  const amount = Number((appeal.fields.amount?.value ?? "").replace(/[^\d.]/g, ""));
  const code = appeal.fields.violation_code?.value ?? "";
  if (!date || !Number.isFinite(amount) || amount <= 0) {
    return "יש לבדוק את סוג ההודעה, תאריך הדוח וסכום הקנס לפני בחירת ההליך בטופס העירוני.";
  }
  const statutoryException = /(?:2\s*\(?א\)?|124)/.test(code);
  const decisionRange = (date >= "2026-02-08" && amount <= 500)
    || (date >= "2026-08-09" && amount >= 750);
  if (decisionRange && !statutoryException) {
    return "לפי תאריך הדוח וסכום הקנס, ייתכן שמדובר בהשגה על החלטה להטיל קנס. יש לאמת את סוג ההודעה והסעיף המודפסים בדוח; המועד נספר מקבלת ההודעה.";
  }
  return "לפי הפרטים הזמינים, ייתכן שמדובר בבקשה לביטול הודעת תשלום קנס. יש לאמת את סוג ההודעה והסעיף המודפסים בדוח; המועד נספר מקבלת הדוח.";
}

/** The error object from a failed appeals request, or null when it is not an API error. */
function appealError(error: unknown): { code?: string; details?: unknown; message?: string } | null {
  if (!axios.isAxiosError(error)) return null;
  const body = error.response?.data as { error?: { code?: string; details?: unknown; message?: string } } | undefined;
  return body?.error ?? null;
}

/** Id of the existing appeal when the server reports a duplicate ticket; otherwise null. */
function duplicateAppealId(error: unknown): string | null {
  const response = appealError(error);
  if (response?.code !== "DUPLICATE_APPEAL") return null;
  const details = response.details as { existing_appeal_id?: unknown } | null;
  const id = details?.existing_appeal_id;
  return typeof id === "string" && /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id) ? id : null;
}

/** Hebrew messages per field from a server validation error. */
function fieldValidationErrors(error: unknown): Record<string, string> {
  const response = appealError(error);
  if (response?.code !== "VALIDATION") return {};
  const details = response.details as { errors?: unknown; field?: unknown } | null;
  const messages: Record<string, string> = {
    ticket_number: "מספר הדוח חייב להכיל 5–15 ספרות.",
    authority: "יש לבחור רשות נתמכת.",
    violation_date: "יש להזין תאריך עבירה תקין.",
    violation_time: "יש להזין שעה תקינה בפורמט HH:MM.",
    violation_reason: "יש להשלים את סיבת הדוח.",
    payment_deadline: "יש להזין תאריך תשלום תקין.",
    applicant_id_number: "מספר תעודת הזהות חייב להכיל תשע ספרות וביקורת תקינה.",
  };
  const found: Record<string, string> = {};
  if (typeof details?.field === "string" && details.field in messages) {
    found[details.field] = details.field === "violation_date" && response.message === "violation_date is in the future"
      ? "תאריך העבירה אינו יכול להיות בעתיד."
      : messages[details.field];
  }
  if (!Array.isArray(details?.errors)) return found;
  for (const item of details.errors) {
    if (!item || typeof item !== "object" || !("loc" in item)) continue;
    const loc = (item as { loc: unknown }).loc;
    const key = Array.isArray(loc) ? loc.at(-1) : null;
    if (typeof key === "string" && key in messages) found[key] = messages[key];
  }
  return found;
}

/**
 * Appeals page: lists the user's appeals and lets them upload a ticket, then guides them through
 * four steps (ticket details, circumstances, draft text, submission to the municipality).
 */
export function AppealsPage() {
  const [meta, setMeta] = useState<AppealsMeta | null>(null);
  const [list, setList] = useState<AppealSummary[]>([]);
  const [appeal, setAppeal] = useState<Appeal | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [duplicateExistingId, setDuplicateExistingId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const actionInFlight = useRef(false);

  const loadList = useCallback(async () => {
    try {
      setList(await appealsApi.list());
    } catch (e) {
      setError(errorMessage(e));
    }
  }, []);

  useEffect(() => {
    appealsApi.meta().then(setMeta, (e: unknown) => setError(errorMessage(e)));
    void loadList();
  }, [loadList]);

  async function run(fn: () => Promise<Appeal | void>) {
    if (actionInFlight.current) return;
    actionInFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const next = await fn();
      if (next) setAppeal(next);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      actionInFlight.current = false;
      setBusy(false);
    }
  }

  async function onUpload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!file || actionInFlight.current) return;
    actionInFlight.current = true;
    setBusy(true);
    setError(null);
    setUploadProgress(0);
    try {
      const created = await appealsApi.upload(file, (pct) => setUploadProgress(pct));
      setAppeal(created);
      void loadList();
    } catch (err) {
      const existingId = duplicateAppealId(err);
      if (existingId) {
        setDuplicateExistingId(existingId);
        setError("כבר קיימת בקשה פעילה עבור הדוח הזה.");
        return;
      }
      setError(errorMessage(err));
    } finally {
      actionInFlight.current = false;
      setBusy(false);
      setUploadProgress(null);
    }
  }

  return (
    <section className="stack narrow appeals-page">
      <h1>{t.title}</h1>
      <p className="warning" role="note">
        {meta?.disclaimer ?? appeal?.disclaimer}
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {duplicateExistingId && (
        <div className="warning stack" role="alert">
          <p>הקובץ כבר משויך לבקשה קיימת. פתיחת הבקשה הקיימת לא תשנה את הנוסח המאושר או את הנתונים שנבדקו.</p>
          <button type="button" className="secondary" onClick={() => void run(async () => {
            const existing = await appealsApi.get(duplicateExistingId);
            setDuplicateExistingId(null);
            return existing;
          })}>המשך לבקשה הקיימת</button>
        </div>
      )}

      {!appeal && (
        <>
          <p className="muted">{t.intro}</p>
          <form className="card stack" onSubmit={onUpload}>
            <label>
              <span className="label">{t.upload}</span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp,application/pdf"
                onChange={(e) => {
                  const f = e.target.files?.[0] ?? null;
                  if (f && f.size > MAX_FILE_SIZE) {
                    setError(t.fileTooLarge);
                    setFile(null);
                    e.target.value = "";
                    return;
                  }
                  setError(null);
                  setFile(f);
                }}
              />
            </label>
            <span className="muted small">{t.uploadHint}</span>
            {uploadProgress !== null && (
              <div>
                <progress value={uploadProgress} max={100} style={{ width: "100%" }} />
                <span className="muted small">{t.uploadProgress(uploadProgress)}</span>
              </div>
            )}
            <button type="submit" disabled={busy || !file}>
              {busy ? t.uploading : t.upload}
            </button>
          </form>
          {list.length > 0 && (
            <div className="card">
              <h2>{t.mine}</h2>
              <ul className="plain">
                {list.map((a) => (
                  <li key={a.id} className="routine-row" data-testid="appeal-row">
                    <span>
                      {a.ticket_number ?? "—"} · {t.statusValues[a.status]}
                      {a.submission_reference && ` · ${a.submission_reference}`}
                    </span>
                    <button type="button" className="link" onClick={() => run(() => appealsApi.get(a.id))}>
                      {t.open}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}

      {appeal && meta && (
        <AppealFlow
          appeal={appeal}
          meta={meta}
          busy={busy}
          run={run}
          onProgress={setAppeal}
          onClose={() => {
            setAppeal(null);
            void loadList();
          }}
        />
      )}
    </section>
  );
}

/** Props shared by the appeal flow and its steps. */
interface FlowProps {
  appeal: Appeal;
  meta: AppealsMeta;
  /** True while an action is running or the appeal is locked. */
  busy: boolean;
  /** Runs an action on the appeal, keeping the screen busy and showing errors. */
  run: (fn: () => Promise<Appeal | void>) => Promise<void>;
  onProgress?: (appeal: Appeal) => void;
  onClose: () => void;
}

/** One appeal: the step navigation, the current step, the ticket summary, and cancel. */
function AppealFlow({ appeal, meta, busy, run, onProgress, onClose }: FlowProps) {
  const locked = appeal.status === "submitted_by_user" || appeal.status === "cancelled";
  const fieldsConfirmed = !["uploaded", "extracted"].includes(appeal.status);
  const completedStage = appeal.draft?.approved ? 4 : appeal.draft ? 3 : fieldsConfirmed ? 2 : 1;
  const [stage, setStage] = useState(completedStage);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [editFields, setEditFields] = useState(!fieldsConfirmed);
  useEffect(() => { if (fieldsConfirmed) setEditFields(false); }, [fieldsConfirmed, appeal.id]);
  useEffect(() => { setStage(completedStage); }, [appeal.id, appeal.status, appeal.draft?.id, completedStage]);
  const stages = ["פרטי הדוח", "נסיבות המקרה", "נוסח הערעור", "הגשה לעירייה"];
  const extractionProblem = Object.values(appeal.fields)
    .map((field) => field.problem)
    .find((problem): problem is string => Boolean(problem));
  const extractionReason: Record<string, string> = {
    extraction_disabled: "קריאת הדוח האוטומטית כבויה כרגע בהגדרת השירות. אפשר להמשיך בהזנה ידנית.",
    provider_misconfigured: "ספק קריאת הדוח אינו מוגדר כראוי. אפשר להמשיך בהזנה ידנית.",
    credentials_missing: "פרטי הגישה לספק קריאת הדוח חסרים. אפשר להמשיך בהזנה ידנית.",
    credentials_expired: "פרטי הגישה לספק קריאת הדוח פגו. אפשר להמשיך בהזנה ידנית.",
    access_denied: "לשירות אין הרשאת קריאת דוחות. אפשר להמשיך בהזנה ידנית.",
    provider_timeout: "ספק קריאת הדוח לא השיב בזמן. אפשר לנסות שוב או להזין ידנית.",
    rate_limited: "ספק קריאת הדוח הגביל את הבקשה. אפשר לנסות שוב מאוחר יותר.",
    extraction_failed: "קריאת הדוח נכשלה. אפשר לנסות שוב או להזין ידנית.",
  };
  return (
    <>
      <div className="row">
        <span className="badge private">{t.statusValues[appeal.status]}</span>
        <button type="button" className="link" onClick={onClose}>
          {t.newAppeal}
        </button>
      </div>
      {!appeal.extraction_ok && appeal.status === "uploaded" && (
        <div className="note stack">
          <span>{extractionReason[extractionProblem ?? ""] ?? t.extractionFailed}</span>
          <button
            type="button"
            disabled={busy}
            onClick={() => run(() => appealsApi.retryExtraction(appeal.id))}
          >
            {t.retryExtraction}
          </button>
        </div>
      )}
      <nav className="appeals-progress" aria-label="שלבי הערעור">
        {stages.map((label, index) => (
          <button key={label} type="button" className={stage === index + 1 ? "active" : ""}
            aria-current={stage === index + 1 ? "step" : undefined}
            disabled={index + 1 > completedStage}
            onClick={() => { setStage(index + 1); if (index === 0) setEditFields(false); }}>
            <span>{index + 1}</span> {label}
          </button>
        ))}
      </nav>
      <div className={`appeals-layout ${stage === 1 ? "stage-one" : ""}`}>
        <main className="appeals-main">
          {stage === 1 && (editFields || !fieldsConfirmed ? (
            <FieldsStep appeal={appeal} meta={meta} busy={busy || locked} run={run} />
          ) : (
            <section className="card stack" aria-label={t.stepFields}>
              <h2>בדקנו את הדוח שלך</h2>
              <p className="muted">מילאנו באופן אוטומטי את הפרטים שזוהו בדוח.</p>
              <TicketSummary appeal={appeal} />
              <button type="button" className="secondary" disabled={locked} onClick={() => setEditFields(true)}>{t.editTicket}</button>
              <button type="button" disabled={locked} onClick={() => setStage(2)}>אישור הפרטים והמשך</button>
            </section>
          ))}
          {stage === 2 && fieldsConfirmed && <QuestionsStep appeal={appeal} meta={meta} busy={busy || locked} run={run} onProgress={onProgress} />}
          {stage === 3 && appeal.draft && <DraftStep appeal={appeal} meta={meta} busy={busy || locked} run={run} onProgress={onProgress} onGoToStep4={() => setStage(4)} />}
          {stage === 4 && appeal.draft?.approved && <SendStep key={appeal.id + appeal.draft.text_hash} appeal={appeal} busy={busy} run={run} />}
        </main>
        <aside className="appeals-sidebar" aria-label="סיכום הדוח" hidden={stage === 1}>
          <TicketSummary appeal={appeal} />
          <p className="muted small">שלב {stage} מתוך 4</p>
        </aside>
      </div>
      {!locked && (
        confirmCancel ? (
          <div className="warning row" role="alertdialog" aria-label={t.cancelConfirm}>
            <span>{t.cancelConfirm}</span>
            <button
              type="button"
              className="danger"
              disabled={busy}
              onClick={() => { setConfirmCancel(false); void run(() => appealsApi.cancel(appeal.id)); }}
            >
              {t.cancelYes}
            </button>
            <button type="button" className="secondary" onClick={() => setConfirmCancel(false)}>
              {t.cancelNo}
            </button>
          </div>
        ) : (
          <button
            type="button"
            className="link"
            onClick={() => setConfirmCancel(true)}
          >
            {t.cancel}
          </button>
        )
      )}
    </>
  );
}

/** Short summary of the ticket's main fields. */
function TicketSummary({ appeal }: { appeal: Appeal }) {
  const fields = appeal.fields;
  const labels: [string, string][] = [
    ["authority", "רשות"], ["ticket_number", "מספר דוח"], ["vehicle_plate", "מספר רכב"],
    ["amount", "סכום"], ["violation_date", "תאריך"], ["violation_time", "שעה"],
    ["location", "מיקום"], ["violation_reason", "סיבת הדוח"],
  ];
  return <dl className="appeals-ticket-summary">{labels.map(([key, label]) => (
    <div key={key}><dt>{label}</dt><dd>{key === "authority" && fields[key]?.value === "tel_aviv" ? "עיריית תל אביב-יפו" : fields[key]?.value || "—"}</dd></div>
  ))}</dl>;
}

/** Step 1: review and correct the extracted ticket fields and the applicant's details. */
function FieldsStep({ appeal, meta, busy, run }: Omit<FlowProps, "onClose">) {
  const [duplicate, setDuplicate] = useState<Appeal | null>(null);
  const initial = useMemo(
    () => Object.fromEntries([...FIELD_ORDER, ...APPLICANT_FIELDS.map(([key]) => key)].map((k) => [k, appeal.fields[k]?.value ?? ""])) as Record<string, string>,
    [appeal.fields],
  );
  const [values, setValues] = useState(initial);
  const [validationErrors, setValidationErrors] = useState<Record<string, string>>({});
  const [expanded, setExpanded] = useState(
    !appeal.extraction_ok || [...REQUIRED].some((key) => !appeal.fields[key]?.value),
  );
  const [ownerIsApplicant, setOwnerIsApplicant] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const previousId = useRef(appeal.id);
  const previousServerValues = useRef(initial);
  useEffect(() => {
    const resetForNewAppeal = previousId.current !== appeal.id;
    if (resetForNewAppeal) previousId.current = appeal.id;
    setValues((current) => {
      if (resetForNewAppeal) return initial;
      const next = { ...current };
      for (const key of [...FIELD_ORDER, ...APPLICANT_FIELDS.map(([name]) => name)]) {
        const serverValue = initial[key];
        const serverMarkedUser = appeal.fields[key]?.source === "user";
        if (current[key] === previousServerValues.current[key] || serverMarkedUser) {
          next[key] = serverValue;
        }
      }
      return next;
    });
    previousServerValues.current = initial;
  }, [appeal.id, appeal.status, appeal.fields, initial]);

  async function viewFile() {
    await run(async () => {
      const blob = await appealsApi.document(appeal.id);
      window.open(URL.createObjectURL(blob), "_blank", "noopener");
    });
  }

  return (
    <form
      className="card stack"
      onSubmit={(e) => {
        e.preventDefault();
        setValidationErrors({});
        void run(async () => {
          try {
            return await appealsApi.updateFields(appeal.id, {
            ticket_number: values.ticket_number.replace(/\D/g, ""),
            authority: values.authority,
            violation_date: values.violation_date,
            violation_time: values.violation_time || null,
            violation_reason: values.violation_reason,
            violation_code: values.violation_code || null,
            vehicle_plate: values.vehicle_plate || null,
            location: values.location || null,
            amount: values.amount || null,
            inspector_note: values.inspector_note || null,
            payment_deadline: values.payment_deadline || null,
            applicant_full_name: values.applicant_full_name || null,
            applicant_id_number: values.applicant_id_number || null,
            applicant_address: values.applicant_address || null,
            vehicle_owner_name: values.vehicle_owner_name || null,
            applicant_phone: values.applicant_phone || null,
            applicant_email: values.applicant_email || null,
            });
          } catch (error) {
            const existingId = duplicateAppealId(error);
            if (existingId) {
              try { setDuplicate(await appealsApi.get(existingId)); } catch { setDuplicate(null); }
            }
            setValidationErrors(fieldValidationErrors(error));
            throw error;
          }
        });
      }}
    >
      <h2>בדקנו את הדוח שלך</h2>
      {duplicate && (
        <div className="warning stack" role="alert" data-testid="duplicate-compare">
          <p>כבר קיימת בקשה פעילה לדוח הזה. הבקשה הקיימת לא תשתנה ולא תימחק, ולא יבוצע חילוץ נוסף.</p>
          <table className="small">
            <thead><tr><th>שדה</th><th>בבקשה הקיימת</th><th>בהעלאה הנוכחית</th></tr></thead>
            <tbody>
              {(["ticket_number", "authority", "violation_date", "violation_reason", "amount"] as const).map((k) => {
                const before = String(duplicate.fields?.[k]?.value ?? "—");
                const now = values[k] || "—";
                return <tr key={k}><td>{t.fieldLabels[k]}</td><td>{before}</td><td>{before !== now ? <strong>{now}</strong> : now}</td></tr>;
              })}
            </tbody>
          </table>
          <button type="button" className="secondary" onClick={() => void run(async () => duplicate)}>המשך לבקשה הקיימת</button>
        </div>
      )}
      <p className="muted">מילאנו באופן אוטומטי את הפרטים שזוהו בדוח.</p>
      <TicketSummary appeal={appeal} />
      <p className="muted" role="status">
        {(() => {
          const kind = appeal.classification?.kind;
          const st = FIELD_ORDER.map((k) => fieldDisplayStatus(k, appeal.fields[k], values[k], kind));
          const applicable = st.filter((x) => x !== "not_applicable").length;
          const ok = st.filter((x) => x === "valid" || x === "user_confirmed" || x === "inferred").length;
          const review = st.filter((x) => x === "low_confidence" || x === "invalid" || x === "conflicting").length;
          return t.populatedFields(ok, applicable, review);
        })()}
      </p>
      <details className="appeals-fields" open={expanded} onToggle={(event) => setExpanded(event.currentTarget.open)}>
        <summary>עריכת פרטי הדוח ופרטי המבקש</summary>
        <div className="stack">
      {FIELD_ORDER.map((k) => {
        const f = appeal.fields[k];
        const isMissingRequired = REQUIRED.has(k) && !values[k];
        const validationStatus = fieldDisplayStatus(k, f, values[k], appeal.classification?.kind);
        return (
          <label key={k} data-testid={`field-${k}`}>
            <span className="label">
              {t.fieldLabels[k]}{" "}
              {isMissingRequired && <span className="badge status-FULL">{t.requiredMissing}</span>}
              {f?.uncertain && !isMissingRequired && <span className="badge status-LIMITED">{t.uncertain}</span>}
              {f?.source === "user" && <span className="muted small">{t.byUser}</span>}
              {f?.source === "inferred_location" && (
                <span className="muted small">{t.inferredLocation}</span>
              )}
              <span className="muted small">{t.fieldStatus[validationStatus as keyof typeof t.fieldStatus] ?? validationStatus}</span>
            </span>
            {k === "authority" ? (
              <select
                value={values[k]}
                required
                onChange={(e) => setValues({ ...values, [k]: e.target.value })}
              >
                <option value="">—</option>
                {meta.authorities.map((a) => (
                  <option key={a.key} value={a.key}>
                    {a.label}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type={
                  k === "violation_date" || k === "payment_deadline"
                    ? "date"
                    : k === "violation_time"
                      ? "time"
                      : "text"
                }
                value={values[k]}
                required={REQUIRED.has(k)}
                dir={k === "ticket_number" || k === "vehicle_plate" ? "ltr" : undefined}
                onChange={(e) => setValues({ ...values, [k]: e.target.value })}
                aria-invalid={Boolean(validationErrors[k])}
              />
            )}
            {validationErrors[k] && <span className="error small" role="alert">{validationErrors[k]}</span>}
          </label>
        );
      })}
      <h3>פרטי המבקש</h3>
      <p className="muted small">יש לאשר את הפרטים שמופיעים בדוח ולהשלים ידנית פרטים חסרים. בעל הרכב אינו בהכרח המבקש.</p>
      {values.vehicle_owner_name && (
        <label className="inline">
          <input type="checkbox" checked={ownerIsApplicant} onChange={(event) => {
            setOwnerIsApplicant(event.target.checked);
            if (event.target.checked && !values.applicant_full_name) {
              setValues({ ...values, applicant_full_name: values.vehicle_owner_name });
            }
          }} />
          האם אתה בעל הרכב?
        </label>
      )}
      {APPLICANT_FIELDS.map(([key, label]) => (
        <label key={key} data-testid={`field-${key}`}>
          <span className="label">{label} {appeal.fields[key]?.uncertain && <span className="badge status-LIMITED">{t.uncertain}</span>}</span>
          <input
            type={key === "applicant_email" ? "email" : "text"}
            value={values[key] ?? ""}
            dir={key === "applicant_id_number" || key === "applicant_phone" || key === "applicant_email" ? "ltr" : undefined}
            pattern={key === "applicant_id_number" ? "[0-9]{9}" : undefined}
            onChange={(e) => setValues({ ...values, [key]: e.target.value })}
            aria-invalid={Boolean(validationErrors[key])}
          />
          {validationErrors[key] && <span className="error small" role="alert">{validationErrors[key]}</span>}
        </label>
      ))}
        </div>
      </details>
      {appeal.review.warnings.includes("applicant_owner_mismatch") && (
        <p className="warning" role="alert">שם בעל הרכב שונה משם המבקש. יש לבדוק מי מגיש את הבקשה.</p>
      )}
      {appeal.review.warnings.includes("authority_location_conflict") && (
        <p className="warning" role="alert">
          רשות מנפיקה ומיקום העבירה אינם תואמים. יש לבדוק ולאשר את הרשות לפני ההמשך.
        </p>
      )}
      {appeal.fields.authority?.source === "inferred_location" && (
        <p className="muted small" role="status">{heAppeals.inferredAuthority}</p>
      )}
      {values.authority && !meta.authorities.some((a) => a.key === values.authority) && (
        <p className="warning" role="alert">
          הרשות שזוהתה ({values.authority}) אינה נתמכת כרגע. ניתן לבחור רק בעיריית תל אביב-יפו; יש לבדוק את פרטי הדוח.
        </p>
      )}
      <div className="booking-actions">
        <button type="submit" disabled={busy}>
          {t.confirmFields}
        </button>
        {appeal.document && !appeal.document.deleted && (
          <>
            <button type="button" className="link" onClick={viewFile}>
              {t.viewFile}
            </button>
            {confirmDelete ? (
              <>
                <span className="muted small">{t.deleteFileConfirm}</span>
                <button
                  type="button"
                  className="danger"
                  disabled={busy}
                  onClick={() => {
                    setConfirmDelete(false);
                    void run(async () => {
                      await appealsApi.deleteDocument(appeal.id);
                      return appealsApi.get(appeal.id);
                    });
                  }}
                >
                  {t.deleteFile}
                </button>
                <button type="button" className="secondary" onClick={() => setConfirmDelete(false)}>
                  {t.cancelNo}
                </button>
              </>
            ) : (
              <button type="button" className="link" onClick={() => setConfirmDelete(true)}>
                {t.deleteFile}
              </button>
            )}
          </>
        )}
        {appeal.document?.deleted && <span className="muted small">{t.fileDeleted}</span>}
      </div>
    </form>
  );
}

/** Step 2: choose the grounds, describe the facts and the evidence, and create the draft. */
function QuestionsStep({ appeal, meta, busy, run, onProgress }: Omit<FlowProps, "onClose">) {
  const isParking = !appeal.classification?.kind || appeal.classification.kind === "regular_parking_ticket";
  const oldGrounds = appeal.grounds ?? (appeal.ground ? [appeal.ground] : []);
  const hasLegacyGrounds = !isParking && oldGrounds.some((key) => PARKING_ONLY_GROUNDS.has(key));
  const [grounds, setGrounds] = useState<string[]>(relevantGroundKeys(appeal.grounds ?? (appeal.ground ? [appeal.ground] : []), isParking));
  const [facts, setFacts] = useState(appeal.facts ?? "");
  const [evidence, setEvidence] = useState(isParking ? appeal.evidence ?? "" : "");
  const [responses, setResponses] = useState<Record<string, string>>(isParking ? appeal.responses ?? {} : {});
  const [draftError, setDraftError] = useState<string | null>(null);
  useEffect(() => {
    setGrounds(relevantGroundKeys(appeal.grounds ?? (appeal.ground ? [appeal.ground] : []), isParking));
    setFacts(appeal.facts ?? "");
    setEvidence(isParking ? appeal.evidence ?? "" : "");
    setResponses(isParking ? appeal.responses ?? {} : {});
  }, [appeal.id, appeal.ground, appeal.grounds, appeal.facts, appeal.evidence, appeal.responses, isParking]);
  const rv = appeal.review;
  const suggestedKeys = suggestedGroundKeys(appeal, facts, isParking);
  const relevantGrounds = isParking ? meta.grounds : meta.grounds.filter((ground) => NON_PARKING_GROUNDS.has(ground.key));
  const suggestedGrounds = suggestedKeys.flatMap((key) => {
    const ground = relevantGrounds.find((candidate) => candidate.key === key);
    return ground ? [ground] : [];
  });
  const additionalGrounds = relevantGrounds.filter((ground) => !suggestedKeys.includes(ground.key));
  const questionnaire = rv.questionnaire ?? [];
  const requiredQuestions = questionnaire.filter((item) =>
    rv.questions.some((question) => question.blocking && question.key === `questionnaire:${item.key}`),
  );
  const answersPayload = () => ({ ground: grounds[0], grounds, facts, evidence, responses });
  return (
    <div className="card stack">
      <h2>ספר לנו מה קרה</h2>
      <p className="muted">אין צורך לנסח בשפה משפטית. תאר את האירוע במילים שלך.</p>
      {rv.deadline && (
        <p className={rv.deadline.status === "ok" ? "note" : "warning"} data-testid="deadline">
          {t.deadline}: {formatDate(rv.deadline.deadline)} ·{" "}
          {rv.deadline.status === "passed" ? t.deadlinePassed : `${rv.deadline.days_left} ${t.daysLeft}`}
        </p>
      )}
      {!rv.deadline && (
        <p className="warning" data-testid="deadline-unknown">
          {t.deadlineUnknown}
        </p>
      )}
      {rv.warnings.filter((w) => !w.startsWith("לא ניתן לקבוע מועד הגשה")).map((w) => (
        <p key={w} className="warning">
          {w}
        </p>
      ))}
      {rv.questions.some((question) => question.blocking && question.key !== "ground") && (
        <div>
          <p className="label">{t.questions}</p>
          <ul data-testid="questions">
            {rv.questions.filter((question) => question.blocking && question.key !== "ground").map((q) => (
              <li key={q.key}>{q.text}</li>
            ))}
          </ul>
        </div>
      )}
      {hasLegacyGrounds && <p className="note" role="status">נימוקים ותשובות ישנים אינם מתאימים לדוח הזה. לחיצה על ״שמור וצור נוסח ערעור״ תשמור אותם בהיסטוריה ותיצור נוסח מההסבר שלך בלבד. אם ברצונך להוסיף טענה על התנהלות הפקח, בחר אותה מחדש.</p>}
      {draftError && <p className="error" role="alert">{draftError}</p>}
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            setDraftError(null);
            const updated = await appealsApi.updateAnswers(appeal.id, answersPayload());
            onProgress?.(updated);
            if (!updated.review.can_draft) return updated;
            try {
              return await appealsApi.createDraft(appeal.id, meta.drafting_provider ?? "deterministic");
            } catch {
              setDraftError("התשובות נשמרו, אך יצירת הנוסח נכשלה. בדוק את הפרטים ונסה שוב.");
              return updated;
            }
          });
        }}
      >
        <fieldset>
          <legend className="label">נימוקים עובדתיים לבקשת הביטול</legend>
          {suggestedGrounds.map((g) => (
            <label key={g.key} className="inline">
              <input
                type="checkbox"
                value={g.key}
                checked={grounds.includes(g.key)}
                onChange={(event) => setGrounds(event.target.checked ? [...grounds, g.key] : grounds.filter((key) => key !== g.key))}
              />
              {g.label}
            </label>
          ))}
        </fieldset>
        <details>
          <summary>נימוקים נוספים (רשות)</summary>
          <fieldset>
            {additionalGrounds.map((g) => (
              <label key={g.key} className="inline">
                <input
                  type="checkbox"
                  value={g.key}
                  checked={grounds.includes(g.key)}
                  onChange={(event) => setGrounds(event.target.checked ? [...grounds, g.key] : grounds.filter((key) => key !== g.key))}
                />
                {g.label}
              </label>
            ))}
          </fieldset>
        </details>
        <label>
          <span className="label">מה קרה בפועל?</span>
          <textarea className="letter" rows={3} value={facts} onChange={(e) => setFacts(e.target.value)} />
        </label>
        {requiredQuestions.map((question) => (
          <label key={question.key} data-testid={`questionnaire-${question.key}`}>
            <span className="label">{question.label}{question.required ? " *" : ""}</span>
            {question.input_type === "choice" ? (
              <select
                required={question.required}
                value={responses[question.key] ?? ""}
                onChange={(event) => setResponses({ ...responses, [question.key]: event.target.value })}
              >
                <option value="">—</option>
                {question.options.map((option) => (
                  <option key={option} value={option}>
                    {heAppeals.questionnaireOptions[option as keyof typeof heAppeals.questionnaireOptions] ?? option}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type={question.input_type}
                required={question.required}
                value={responses[question.key] ?? ""}
                onChange={(event) => setResponses({ ...responses, [question.key]: event.target.value })}
              />
            )}
          </label>
        ))}
        {appeal.case_summary && (
          <div className="note" data-testid="case-summary">
            <strong>{heAppeals.caseSummary}</strong>
            <pre>{appeal.case_summary}</pre>
          </div>
        )}
        <div className="booking-actions">
          <button type="submit" disabled={busy || (!facts.trim() && grounds.length === 0)}>
            {busy ? t.draftingProgress : t.makeDraft}
          </button>
        </div>
      </form>
    </div>
  );
}

/** Step 3: read, edit, rewrite and approve the draft appeal text. */
function DraftStep({ appeal, meta, busy, run, onProgress, onGoToStep4 }: Omit<FlowProps, "onClose"> & { onGoToStep4: () => void }) {
  const draft = appeal.draft!;
  const generationProvider = draft.generation_metadata?.provider;
  const generationStatus = draft.edited_by_user || draft.generation_metadata?.edited_by_user
    ? t.draftManuallyEdited
    : generationProvider === "bedrock"
      ? t.draftAiGenerated
      : generationProvider === "deterministic_fallback"
        ? t.draftFallback
        : t.draftDeterministic;
  const storageKey = `appeal-draft-${appeal.id}-${draft.id}`;
  const [body, setBody] = useState(() => {
    try {
      const saved = sessionStorage.getItem(storageKey);
      if (saved && saved !== draft.body) return saved;
    } catch { /* private mode */ }
    return draft.body;
  });
  const [copyMsg, setCopyMsg] = useState<string | null>(null);
  const [autoSaved, setAutoSaved] = useState(false);
  const [draftError, setDraftError] = useState<string | null>(null);
  const displayedDraftId = useRef(draft.id);
  useEffect(() => {
    if (displayedDraftId.current !== draft.id) {
      try { sessionStorage.removeItem(`appeal-draft-${appeal.id}-${displayedDraftId.current}`); } catch { /* private mode */ }
      displayedDraftId.current = draft.id;
      setBody(draft.body);
    }
  }, [appeal.id, draft.id, draft.body]);
  const dirty = body !== draft.body;

  useEffect(() => {
    if (!dirty) return;
    const timer = setTimeout(() => {
      try { sessionStorage.setItem(storageKey, body); setAutoSaved(true); } catch { /* ignore */ }
    }, 1000);
    return () => clearTimeout(timer);
  }, [body, dirty, storageKey]);

  useEffect(() => {
    if (!dirty) {
      try { sessionStorage.removeItem(storageKey); } catch { /* ignore */ }
      setAutoSaved(false);
    }
  }, [dirty, storageKey]);

  async function copyDraft() {
    try {
      await navigator.clipboard.writeText(cleanDraftText(body));
      setCopyMsg(t.copyDraftDone);
    } catch {
      setCopyMsg(t.copyDraftFailed);
    }
    setTimeout(() => setCopyMsg(null), 3000);
  }

  return (
    <div className="card stack">
      <h2>{t.stepDraft}</h2>
      <p className="muted small" role="status">{generationStatus}</p>
      {draft.generation_metadata?.requires_user_confirmation && (
        <p className="warning" role="alert">יש לבדוק ולאשר את הניסוח והעובדות לפני המשך.</p>
      )}
      {[...(draft.generation_metadata?.conflicts ?? []), ...(draft.generation_metadata?.missing_information ?? []), ...(draft.generation_metadata?.warnings ?? [])].map((warning, index) => (
        <p className="warning" key={`${index}-${warning}`} role="status">{warning}</p>
      ))}
      <p className="muted small">{t.draftHint}{dirty && <> · {autoSaved ? "שינויים לא שמורים בשרת; נשמרו זמנית בלשונית זו" : "שינויים לא שמורים בשרת"}</>}</p>
      {draftError && <p className="error" role="alert">{draftError}</p>}
      {generationProvider !== "bedrock" && (
        <div className="stack">
          <button type="button" disabled={busy || dirty || meta.drafting_provider !== "bedrock"} onClick={() => {
            setDraftError(null);
            void run(async () => {
              try { return await appealsApi.createDraft(appeal.id, "bedrock"); }
              catch { setDraftError("הסוכן המשפטי לא הצליח ליצור נוסח מאומת. הנוסח הבסיסי והאישור הקודם נשמרו; ניתן לנסות שוב רק לאחר אישור שימוש ב־AI."); return appeal; }
            });
          }}>שפר את הערעור באמצעות הסוכן המשפטי</button>
          {meta.drafting_provider !== "bedrock" && <p className="muted small">יצירת נוסח מקצועי באמצעות AI אינה זמינה כרגע. הנוסח המוצג הוא תבנית בסיסית.</p>}
        </div>
      )}
      <textarea
        aria-label={t.stepDraft}
        className="letter"
        dir="rtl"
        rows={16}
        value={body}
        onChange={(e) => setBody(e.target.value)}
      />
      {(draft.unfilled_placeholders ?? []).length > 0 && (
        <p className="warning" data-testid="placeholders">
          {t.placeholders} {(draft.unfilled_placeholders ?? []).join(", ")}
        </p>
      )}
      {draft.generation_metadata?.previous_body && !dirty && (
        <div className="letter letter-preview" aria-label="תצוגת השינויים בנוסח" dir="rtl">
          {highlightedDraft(draft.generation_metadata.previous_body, draft.body)}
        </div>
      )}
      {generationProvider === "bedrock" && (
        <div className="booking-actions" aria-label="שיפור נוסח בעזרת AI">
          {([
            ["improve", "שפר ניסוח"],
            ["formal", "סגנון משפטי רשמי"],
            ["strengthen", "חזק טענות מבוססות"],
            ["shorten", "קצר את המכתב"],
          ] as const).map(([action, label]) => (
            <button key={action} type="button" className="secondary" disabled={busy || dirty} onClick={() => {
              setDraftError(null);
              void run(async () => {
                try { return await appealsApi.reviseDraft(appeal.id, action, draft.id, draft.text_hash); }
                catch { setDraftError("שיפור הנוסח נכשל. הטיוטה הקיימת נשמרה ללא שינוי."); return appeal; }
              });
            }}>{label}</button>
          ))}
        </div>
      )}
      <div className="booking-actions">
        <button type="button" className="secondary" disabled={busy || !dirty} onClick={() => void run(() => appealsApi.editDraft(appeal.id, body))}>
          {t.saveDraft}
        </button>
        <button
          type="button"
          className="secondary"
          onClick={() => void copyDraft()}
          aria-live="polite"
        >
          {copyMsg ?? t.copyDraft}
        </button>
        <button
          type="button"
          disabled={busy || (!dirty && !draft.approved && (draft.unfilled_placeholders ?? []).length > 0)}
          onClick={() => { if (!dirty && draft.approved) { onGoToStep4(); return; } void run(async () => {
            setDraftError(null);
            let latest: Appeal = appeal;
            try {
              if (dirty) {
                latest = await appealsApi.editDraft(appeal.id, body);
                onProgress?.(latest);
              }
              if (!latest.draft) throw new Error("draft_missing");
              return await appealsApi.approve(appeal.id, latest.draft.id, latest.draft.text_hash);
            } catch {
              setDraftError("לא ניתן לאשר את הנוסח. השינויים שנשמרו נשארו בטיוטה; בדוק את הגרסה האחרונה ונסה שוב.");
              return latest;
            }
          }); }}
        >
          {t.approve}
        </button>
        {draft.approved && <span className="success">{t.approved}</span>}
      </div>
    </div>
  );
}

/** Step 4: copy the approved text and open the municipal form pre-filled; the user submits it and records the confirmation number. */
function SendStep({ appeal, busy, run }: Omit<FlowProps, "onClose" | "meta">) {
  const draft = appeal.draft!;
  const [copyMsg, setCopyMsg] = useState<string | null>(null);
  const [consent, setConsent] = useState(false);
  const [prepared, setPrepared] = useState(appeal.status === "pending_user_submit");
  const [ref, setRef] = useState("");
  const [reportConsent, setReportConsent] = useState(false);
  const [launchError, setLaunchError] = useState<string | null>(null);
  const [launchStatus, setLaunchStatus] = useState<string | null>(null);
  const [bridgePolling, setBridgePolling] = useState(false);
  const [bridgeReady, setBridgeReady] = useState<boolean | null>(null);
  const [key] = useState(newKey);
  const [offline, setOffline] = useState(false);
  const [attempt, retry] = useState(0);
  const [notice, setNotice] = useState("");
  const [personal, setPersonal] = useState(false);
  const [filled, setFilled] = useState<string[]>([]);
  const classification = appeal.classification;
  const verified = classification?.normalized_authority === "tel_aviv" && !classification.uncertain && classification.supported && !classification.conflicts.length;
  const isParking = verified && classification.kind === "regular_parking_ticket";
  const isMunicipal = verified && classification.kind === "scooter_ticket";
  const names: Record<string, string> = { vehicle_plate: "מספר רכב", filing_category: "סוג הפנייה", ticket_number: "מספר הדוח", phone: "טלפון", email: "דואר אלקטרוני", id_number: "מספר מזהה", letter: "נוסח הערעור" };
  const routeUrl = isParking
    ? "https://parking.tel-aviv.gov.il/ParkingReports?reportType=cancel"
    : "https://www5.tel-aviv.gov.il/TlvFormCollection/TlvAgds/AgdshRequest/Default.aspx";
  const target = isParking ? "authority" : "municipal";
  const unmetRequirements = [
    ...(busy ? ["המערכת מעבדת בקשה קודמת"] : []),
    ...(bridgePolling ? ["המילוי הקודם עדיין מתבצע בחלון העירייה"] : []),
    ...(bridgeReady !== true ? [offline ? "גשר המילוי אינו זמין במחשב" : "בודק זמינות גשר המילוי"] : []),
    ...(!consent ? ["יש לאשר העברת פרטי הדוח המאושרים"] : []),
    ...(isMunicipal && !notice ? ["יש לבחור את סוג ההודעה המודפס בדוח"] : []),
    ...(!appeal.autofill_sites.includes(target) ? ["מסלול המילוי אינו מאומת עבור סוג הדוח הזה"] : []),
  ];

  useEffect(() => {
    if (!isParking && !isMunicipal) return;
    let active = true;
    fetch("http://127.0.0.1:8765/health")
      .then((response) => response.ok ? response.json() : Promise.reject())
      .then((state: { live_transfer_enabled?: boolean }) => { if (active) setBridgeReady(state.live_transfer_enabled === true); })
      .catch(() => { if (active) { setBridgeReady(false); setOffline(true); } });
    return () => { active = false; };
  }, [isParking, isMunicipal, attempt]);

  useEffect(() => {
    if (!bridgePolling) return;
    let active = true;
    const labels: Record<string, string> = {
      browser_opening: "הדפדפן נפתח כעת",
      browser_opened: "הדפדפן נפתח",
      ticket_verification_required: "פרטי הדוח תואמים. יש ללחוץ על ״אימות דוח״ באתר העירייה ולהמתין לתוצאה",
      invalid_vehicle_plate: "מספר הרכב חסר או אינו מתאים לטופס",
      conflicting_vehicle_plate: "מספר הרכב בטופס שונה. המילוי נעצר",
      authentication_required: "נדרשת הזדהות באתר העירייה",
      fields_discovered: "שדות הטופס זוהו",
      filling_in_progress: "השדות המאומתים מתמלאים",
      ready_for_user_review: "הטופס מוכן לבדיקה שלך",
      manual_completion_required: "לא מולאו שדות אוטומטית; יש להשלים את הטופס ידנית",
      failed: "פתיחת הדפדפן או המילוי נכשלו",
      selector_unverified: "שדות המסך הנוכחי לא אומתו. יש להמשיך ידנית",
      validation_failed: "העירייה לא קיבלה את הערך. יש לבדוק אותו בחלון העירייה",
      category_conflict: "כבר נבחר סוג פנייה אחר. בדוק את הטופס",
      municipal_page_changed: "מבנה הטופס השתנה. המילוי נעצר",
      conflicting_ticket_number: "מספר הדוח בטופס שונה. המילוי נעצר",
      invalid_phone: "מספר הנייד אינו בתבנית הנדרשת. בדוק אותו בחלון העירייה",
      invalid_email: "יש לבדוק את כתובת הדואר האלקטרוני בחלון העירייה",
      invalid_id_number: "יש לבדוק את המספר המזהה בחלון העירייה",
      conflicting_id_number: "בשדה המזהה כבר קיים ערך שונה. הוא לא הוחלף",
      conflicting_phone: "בשדה הטלפון כבר קיים ערך שונה. הוא לא הוחלף",
      conflicting_email: "בשדה הדואר האלקטרוני כבר קיים ערך שונה. הוא לא הוחלף",
      invalid_ticket_number: "מספר הדוח חסר או אינו מתאים לטופס",
      browser_closed: "חלון העירייה נסגר",
    };
    let pending = false;
    const poll = async () => {
      if (pending || !active) return;
      pending = true;
      const token = getToken();
      if (!token) { setBridgePolling(false); return; }
      try {
        const response = await fetch("http://127.0.0.1:8765/status", {
          method: "POST",
          headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
          body: JSON.stringify({ appeal_id: appeal.id }),
        });
        if (!response.ok) throw new Error("status_unavailable");
        const state = await response.json() as { status: string; filled_keys: string[]; unverified_keys: string[] };
        if (!active) return;
        setFilled(state.filled_keys);
        const reason = state.status.startsWith("text_limit:") ? "מגבלת תווים בטופס " + state.status.split(":")[1] + ". נדרש אישור נוסח קצר בנפרד" : "יש לבדוק את הנתונים בחלון העירייה ולהשלים ידנית";
        const closed = state.status === "browser_closed";
        const waiting = state.status === "authentication_required";
        const next = isParking
          ? "בדוק את המספר המזהה ואת הטלפון או הדואר האלקטרוני. המשך בעצמך לקבלת קוד האימות."
          : "בדוק את סוג הפנייה, מספר הדוח והמזהה. השלם בעצמך את האימות באתר העירייה.";
        const hint = closed
          ? "הנתונים מתייחסים לחלון שנסגר. אם טרם הגשת, אפשר לפתוח את הטופס מחדש."
          : waiting ? next : "";
        setLaunchStatus(`${labels[state.status] ?? reason}. שדות שמולאו ואומתו בחלון העירייה: ${state.filled_keys.length}. ${hint}`);
        if (state.status === "failed" || closed) setBridgePolling(false);
      } catch {
        if (active) { setLaunchStatus("לא ניתן לקבל עדכון מהדפדפן המקומי. בדוק את החלון והשלם את הטופס בעצמך."); setBridgePolling(false); }
      } finally { pending = false; }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 2000);
    return () => { active = false; window.clearInterval(timer); };
  }, [appeal.id, bridgePolling, isParking]);

  async function copyDraft() {
    try {
      await navigator.clipboard.writeText(draft.body);
      setCopyMsg(t.copyDraftDone);
    } catch {
      setCopyMsg(t.copyDraftFailed);
    }
    setTimeout(() => setCopyMsg(null), 3000);
  }

  if (appeal.status === "submitted_by_user") {
    return (
      <div className="card">
        <p className="success" data-testid="submitted">
          {t.submitted} <strong dir="ltr">{appeal.submission_reference}</strong>{" "}
          {appeal.autofill_target === "demo" && t.demoNote}
        </p>
      </div>
    );
  }

  return (
    <div className="card stack">
      <h2>{t.stepSend}</h2>
      <p className="success" role="status">נוסח הערעור אושר ונשמר.</p>
      <pre className="letter" data-testid="approved-draft">{draft.body}</pre>
      <p className="note">{isParking ? t.sendIntro : "נוסח הערעור מוכן לבדיקה. פתח את טופס הדוחות העירוניים, בחר את סוג הפנייה המתאים לדוח ושלח בעצמך."}</p>
      <p className="label">עיריית תל אביב-יפו</p>
      {(isParking || isMunicipal) && <a href={routeUrl} target="_blank" rel="noreferrer">
        {isParking ? "פתיחת טופס ביטול דוח חניה בעיריית תל אביב-יפו" : "פתיחת טופס פניות בנושא דוחות עירוניים בעיריית תל אביב-יפו"}
      </a>}
      {isMunicipal && <p className="warning">{municipalProcedureHint(appeal)} יש לבחור בעצמך את סוג הפנייה לפי ההודעה שבידך ולהשלים CAPTCHA. בשלב הראשון ניתן למלא סוג פנייה, מספר דוח ומזהה מאושר; יתר השדות דורשים בדיקה ידנית.</p>}
      {!isParking && !isMunicipal && <p className="warning">לא אומת מסלול הגשה לסוג הדוח הזה. יש לבדוק את פרטי הדוח מול הרשות.</p>}
      <p className="muted small">יש למלא את הטופס באתר העירייה. ניתן להעתיק אליו את הנוסח המאושר.</p>
      {isParking && <p className="muted small">האתר מפנה תחילה להזדהות. לאחר ההזדהות ניתן למלא מספר רכב ומספר דוח. אימות הדוח והמעבר לשלב הבא בידיך.</p>}
      {(isParking || isMunicipal) && <p className="muted small" role="status">מצב גשר המילוי: {bridgeReady === null ? "בודק זמינות" : bridgeReady ? "זמין לפתיחת דפדפן" : offline ? "אין חיבור לגשר במחשב" : "המילוי האוטומטי אינו פעיל כרגע. ניתן לפתוח את אתר העירייה ולמלא ידנית"}. הסכמתך להעברת פרטים ניתנת בנפרד.</p>}
      <button type="button" className="secondary" onClick={() => void copyDraft()}>
        {copyMsg ?? t.copyDraft}
      </button>
      <details>
        <summary>הצג פרטים להשלמה</summary>
        {[...FIELD_ORDER.map(k => [k, t.fieldLabels[k]] as const), ...APPLICANT_FIELDS].map(([k, label]) => {
          const value = appeal.fields[k]?.value;
          return <p key={k}>{label} · {value || "חסר"} {value && <button type="button" className="secondary" onClick={() => void navigator.clipboard.writeText(value).then(() => setCopyMsg(t.copyDraftDone)).catch(() => setCopyMsg(t.copyDraftFailed))}>העתק {label}</button>}</p>;
        })}
        <p>לאחר ההזדהות יש לבדוק את מספר הדוח, להעתיק את הנוסח המאושר ולצרף מסמכים באופן ידני. המילוי האוטומטי דורש את הגשר במחשב המק.</p>
      </details>
      {isMunicipal && <label>סוג ההודעה כפי שמודפס בדוח
        <select value={notice} onChange={e => { setNotice(e.target.value); setConsent(false); }}>
          <option value="">יש לבדוק ולבחור לפני המילוי</option>
          <option value="fine_notice">הודעת תשלום קנס — בקשה לביטול</option>
          <option value="fine_decision">החלטה להטיל קנס — השגה</option>
        </select>
      </label>}
      {(isParking || isMunicipal) && <label className="inline"><input type="checkbox" checked={personal} onChange={e => setPersonal(e.target.checked)} />
        {isParking ? "בדקתי ואני מאשר להעביר את מספר הזהות ופרטי הקשר המוצגים בפרטים להשלמה" : "בדקתי שמספר הזהות בפרטים להשלמה זהה למזהה המודפס בדוח ואני מאשר להעבירו"}
      </label>}
      {(isParking || isMunicipal) && <label className="inline">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        {t.consent}
      </label>}
      {(isParking || isMunicipal) && <div className="warning" role="status" aria-live="polite">
        <strong>דרישות למילוי אוטומטי</strong>
        {unmetRequirements.length > 0 ? <ul>{unmetRequirements.map((item) => <li key={item}>{item}</li>)}</ul> : <p>כל הדרישות מולאו. אפשר לפתוח את חלון העירייה.</p>}
        {!appeal.fields.applicant_id_number?.value && <p>מספר מזהה מאומת אינו זמין. אפשר להמשיך במילוי החלקי; יש להשלים את הזיהוי ידנית באתר העירייה.</p>}
      </div>}
      {(isParking || isMunicipal) && <button
        type="button"
        disabled={busy || bridgePolling || !consent || (isMunicipal && !notice) || bridgeReady !== true || !appeal.autofill_sites.includes(isParking ? "authority" : "municipal")}
        onClick={() => void run(async () => {
          setLaunchError(null);
          setLaunchStatus(null);
          setFilled([]);
          try {
            const token = getToken();
            if (!token) throw new Error("missing_token");
            const challenge = await fetch("http://127.0.0.1:8765/challenge", { method: "POST" });
            if (!challenge.ok) throw new Error("bridge_unavailable");
            const { nonce } = await challenge.json() as { nonce: string };
            const launch = await fetch("http://127.0.0.1:8765/launch", {
              method: "POST",
              headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
              body: JSON.stringify({ nonce, appeal_id: appeal.id, text_hash: draft.text_hash, target: isParking ? "authority" : "municipal", confirm: consent, personal_confirmed: personal, notice_type: notice || null }),
            });
            if (!launch.ok) {
              const reason = await launch.json().catch(() => ({})) as { error?: string };
              if (reason.error === "invalid_auth") { setLaunchError("נדרשת כניסה מחדש לחשבון"); return; }
              if (reason.error === "stale_draft") { setLaunchError("הנוסח או פרטי הדוח השתנו. רענן ובדוק את האישור"); return; }
              if (reason.error === "approved_package_unavailable") { setLaunchError("לא ניתן לאמת את הנוסח המאושר ואת מסלול ההגשה"); return; }
              throw new Error(reason.error === "live_transfer_disabled" ? "live_transfer_disabled" : reason.error === "already_open" ? "already_open" : "launch_failed");
            }
            const outcome = await launch.json() as { status?: string; filled_keys?: string[]; unverified_keys?: string[] };
            if (launch.status !== 202 || outcome.status !== "browser_opening") throw new Error("launch_failed");
            setLaunchStatus("בקשת הפתיחה התקבלה. ממתינים לאימות השדות בחלון העירייה.");
            setBridgePolling(true);
            setPrepared(true);
            return appealsApi.get(appeal.id);
          } catch (error) {
            setLaunchError(error instanceof Error && error.message === "live_transfer_disabled"
              ? "המילוי האוטומטי אינו פעיל כרגע. ניתן לפתוח את אתר העירייה ולמלא ידנית."
              : error instanceof Error && error.message === "already_open"
                ? "חלון העירייה כבר פתוח. סגור אותו לפני ניסיון חוזר."
              : "לא ניתן לפתוח את הדפדפן המקומי. הפעל את גשר Appeals במחשב ונסה שוב.");
          }
        })}
      >פתח את אתר העירייה ומלא את הערעור</button>}
      {(isParking || isMunicipal) && <button type="button" className="secondary" onClick={() => window.open(routeUrl, "_blank", "noopener,noreferrer")}>פתח את אתר העירייה ללא מילוי אוטומטי</button>}
      {(launchError || bridgeReady === false || launchStatus && !bridgePolling) && <button type="button" className="secondary" onClick={() => { setOffline(false); setBridgeReady(null); setLaunchError(null); setLaunchStatus(null); setFilled([]); retry(n => n + 1); }}>נסה שוב</button>}

      {launchError && <p className="error" role="alert">{launchError}</p>}
      {launchStatus && <div role="status">
        <p className="note">{launchStatus}</p>
        {filled.length > 0 && <ul>{filled.map(k => <li key={k}>✓ {names[k] ?? k}</li>)}</ul>}
      </div>}
      {prepared && (
        <div className="stack">
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              void run(() => appealsApi.markSubmitted(appeal.id, ref.trim(), key));
            }}
          >
            <h3>{t.reportTitle}</h3>
            <label>
              <span className="label">{t.confirmationNumber}</span>
              <input value={ref} dir="ltr" onChange={(e) => setRef(e.target.value)} />
            </label>
            <label className="inline">
              <input
                type="checkbox"
                checked={reportConsent}
                onChange={(e) => setReportConsent(e.target.checked)}
              />
              {t.reportConsent}
            </label>
            <button type="submit" disabled={busy || !reportConsent || ref.trim().length < 3}>
              {t.report}
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
