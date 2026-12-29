import { useMemo, useState } from "react";
import { errorMessage } from "../api/client";
import { marketplaceApi } from "../api/services";
import { addAvailabilityWindow, generateWeeklyWindows, removeAvailabilityRange } from "../lib/hostAvailability";
import { formatDateTime, localInputToUtcIso, toLocalInput } from "../lib/time";
import { he } from "../i18n/he";
import type { Booking, Listing, PackageType } from "../types";

/** The calendar views the host can switch between. */
type View = "month" | "week" | "day";
/** Props: the listing to edit, its bookings, and a callback to reload after a change. */
interface Props { listing: Listing; bookings: Booking[]; onChanged: () => Promise<void>; }
/** Short Hebrew weekday names, Sunday first. */
const DAYS = ["א׳", "ב׳", "ג׳", "ד׳", "ה׳", "ו׳", "ש׳"];
/** The date part (YYYY-MM-DD) of a Date. */
function dateKey(date: Date) { return date.toISOString().slice(0, 10); }
/** The date `offset` days after the YYYY-MM-DD `key`. */
function addDays(key: string, offset: number) { const date = new Date(`${key}T12:00:00Z`); date.setUTCDate(date.getUTCDate() + offset); return dateKey(date); }
/** A datetime-local value for the given date at the given whole hour. */
function timeFor(date: string, hour: number) { return `${date}T${String(hour).padStart(2, "0")}:00`; }
/** The weekday (0 = Sunday) of the first day of the month that contains `key`. */
function weekdaysInMonth(key: string) { return new Date(`${key.slice(0, 7)}-01T12:00:00Z`).getUTCDay(); }
/** The Jerusalem calendar date of a UTC ISO time. */
function localDate(iso: string) { return toLocalInput(new Date(iso)).slice(0, 10); }

/**
 * Host tool to manage a listing's availability: month, week and day views showing free,
 * booked and requested hours, plus actions to open or block a range and to repeat weekly.
 */
export function HostAvailabilityCalendar({ listing, bookings, onChanged }: Props) {
  const today = toLocalInput(new Date()).slice(0, 10);
  const [anchor, setAnchor] = useState(today);
  const [view, setView] = useState<View>("week");
  const [from, setFrom] = useState(toLocalInput(new Date(Date.now() + 2 * 3600_000)).slice(0, 16));
  const [until, setUntil] = useState(toLocalInput(new Date(Date.now() + 4 * 3600_000)).slice(0, 16));
  const [packageType, setPackageType] = useState<PackageType>("hourly");
  const [price, setPrice] = useState("15");
  const [weekdays, setWeekdays] = useState<number[]>([1, 2, 3, 4, 5]);
  const [repeatFrom, setRepeatFrom] = useState(today);
  const [repeatStart, setRepeatStart] = useState("08:00");
  const [repeatEnd, setRepeatEnd] = useState("18:00");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const month = anchor.slice(0, 7);
  const monthFirst = `${month}-01`;
  const firstCell = weekdaysInMonth(anchor);
  const monthDays = useMemo(() => Array.from({ length: 42 }, (_, i) => addDays(monthFirst, i - firstCell)), [monthFirst, firstCell]);
  const weekStart = addDays(anchor, -new Date(`${anchor}T12:00:00Z`).getUTCDay());
  const weekDays = Array.from({ length: 7 }, (_, i) => addDays(weekStart, i));
  const shownDays = view === "day" ? [anchor] : view === "week" ? weekDays : [];

  /** For one hour cell: whether it is available, and the booking or pending request that overlaps it. */
  function stateAt(date: string, hour: number) {
    const start = new Date(localInputToUtcIso(timeFor(date, hour))).getTime();
    const end = new Date(localInputToUtcIso(timeFor(date, hour + 1))).getTime();
    const available = listing.availability_windows.some((w) => new Date(w.start_at).getTime() <= start && new Date(w.end_at).getTime() >= end);
    const booking = bookings.find((b) => new Date(b.start_at).getTime() < end && new Date(b.end_at).getTime() > start && ["held", "confirmed", "in_use"].includes(b.status));
    const request = bookings.find((b) => b.status === "pending" && new Date(b.start_at).getTime() < end && new Date(b.end_at).getTime() > start);
    return { available: available && !booking, booking, request };
  }
  /** Saves the new set of availability windows to the server, then reloads. */
  async function save(windows: typeof listing.availability_windows | ReturnType<typeof generateWeeklyWindows>) {
    setBusy(true); setError(null); setNotice(null);
    try {
      await marketplaceApi.updateListingWindows(listing.id, windows.map((w) => ({ start_at: w.start_at, end_at: w.end_at, package_type: w.package_type, price: Number(w.price) })));
      await onChanged(); setNotice("היומן נשמר.");
    } catch (reason) { setError(errorMessage(reason)); }
    finally { setBusy(false); }
  }
  /** Removes the chosen range from the availability (the last window cannot be removed). */
  async function blockRange() {
    try {
      const remaining = removeAvailabilityRange(listing.availability_windows, localInputToUtcIso(from), localInputToUtcIso(until));
      if (!remaining.length) { setError("אי אפשר לחסום את החלון האחרון; השהה את החניה כדי לסגור את כל הזמינות."); return; }
      await save(remaining);
    } catch (reason) { setError(reason instanceof Error ? reason.message : errorMessage(reason)); }
  }
  /** Adds the chosen range, at the chosen package and price, to the availability. */
  async function openRange() {
    try {
      const start_at = localInputToUtcIso(from), end_at = localInputToUtcIso(until);
      if (new Date(end_at) <= new Date(start_at)) throw new Error("שעת היציאה חייבת להיות אחרי שעת הכניסה.");
      const interval = { start_at, end_at, package_type: packageType, price: Number(price) };
      const result = addAvailabilityWindow(listing.availability_windows, interval);
      await save(result);
    } catch (reason) { setError(reason instanceof Error ? reason.message : errorMessage(reason)); }
  }
  /** Adds the same time window on the selected weekdays for the coming weeks. */
  async function repeatWeekly() {
    try {
      if (!weekdays.length || Number(price) < 0) throw new Error("בחר ימים ומחיר תקין.");
      let windows: ReturnType<typeof generateWeeklyWindows> = listing.availability_windows.map((w) => ({ start_at: w.start_at, end_at: w.end_at, package_type: w.package_type, price: Number(w.price) }));
      const generated = generateWeeklyWindows(repeatFrom, weekdays, repeatStart, repeatEnd, packageType, Number(price));
      for (const interval of generated) windows = addAvailabilityWindow(windows, interval);
      await save(windows);
    } catch (reason) { setError(reason instanceof Error ? reason.message : errorMessage(reason)); }
  }
  function navigate(direction: number) { if (view === "month") { const date = new Date(`${monthFirst}T12:00:00Z`); date.setUTCMonth(date.getUTCMonth() + direction); setAnchor(dateKey(date)); } else setAnchor(addDays(anchor, direction * (view === "week" ? 7 : 1))); }
  const requestDayStart = localInputToUtcIso(timeFor(anchor, 0));
  const requestDayEnd = localInputToUtcIso(timeFor(addDays(anchor, 1), 0));
  const requestRows = bookings.filter((b) => b.status === "pending" && b.end_at > requestDayStart && b.start_at < requestDayEnd);
  return <section className="host-calendar card" aria-label={`יומן ${listing.listing_metadata?.title ?? "חניה"}`}>
    <header className="calendar-toolbar"><h3>{listing.listing_metadata?.title ?? "חניה"}</h3><div className="row"><button type="button" className="secondary" onClick={() => navigate(-1)} aria-label="תקופה קודמת">‹</button><input aria-label="חודש ביומן" type="month" value={month} onChange={(event) => event.target.value && setAnchor(`${event.target.value}-01`)} /><button type="button" className="secondary" onClick={() => navigate(1)} aria-label="תקופה הבאה">›</button></div><div className="host-calendar-views">{([["month","חודש"],["week","שבוע"],["day","יום"]] as const).map(([id,label]) => <button type="button" key={id} className={view === id ? "selected" : "secondary"} aria-pressed={view===id} onClick={() => setView(id)}>{label}</button>)}</div></header>
    {view === "month" ? <div className="host-month-grid" role="grid" aria-label="תצוגת חודש">{DAYS.map((day) => <strong key={day}>{day}</strong>)}{monthDays.map((day) => { const available = listing.availability_windows.some((w) => localDate(w.start_at) <= day && localDate(w.end_at) >= day); const reserved = bookings.some((b) => localDate(b.start_at) === day && ["held","confirmed","in_use"].includes(b.status)); return <button role="gridcell" type="button" key={day} className={`${day.slice(0,7) !== month ? "outside-month" : ""} ${available ? "is-available" : ""} ${reserved ? "is-booked" : ""}`} aria-label={`${day}${available ? ", יש זמינות" : ", חסום"}${reserved ? ", הזמנה" : ""}`} onClick={() => { setAnchor(day); setView("day"); }}>{Number(day.slice(-2))}{available && <i/>}</button>; })}</div> : <div className="host-timeline" dir="ltr"><div className="timeline-days"><span/> {shownDays.map((day) => <button type="button" key={day} onClick={() => {setAnchor(day); setView("day");}}>{new Intl.DateTimeFormat("he-IL",{timeZone:"Asia/Jerusalem",weekday:"short",day:"numeric",month:"short"}).format(new Date(localInputToUtcIso(`${day}T12:00`)))}</button>)}</div>{Array.from({length:24},(_,hour)=><div className="timeline-row" key={hour}><time>{String(hour).padStart(2,"0")}:00</time>{shownDays.map((day)=><div key={day} className="timeline-cell" data-available={stateAt(day,hour).available || undefined} title={stateAt(day,hour).available ? "זמין" : "חסום או תפוס"}>{stateAt(day,hour).booking && <span className="timeline-booking">{stateAt(day,hour).booking!.status === "confirmed" ? "הזמנה" : "החזקה"}</span>}{stateAt(day,hour).request && <span className="timeline-request">בקשה</span>}</div>)}</div>)}</div>}
    {requestRows.map((request) => <p className="calendar-request" key={request.id}>בקשת הזמנה · {formatDateTime(request.start_at)} – {formatDateTime(request.end_at)} · ₪{Number(request.total).toFixed(2)}</p>)}
    <details className="calendar-edit-tools"><summary>חסימה, פתיחה וזמינות חוזרת</summary><div className="row"><label>מתאריך ושעה<input type="datetime-local" value={from} onChange={(e) => setFrom(e.target.value)}/></label><label>עד תאריך ושעה<input type="datetime-local" value={until} onChange={(e) => setUntil(e.target.value)}/></label><label>סוג מחיר<select value={packageType} onChange={(e) => setPackageType(e.target.value as PackageType)}>{Object.entries(he.listing.package).map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label><label>מחיר ₪<input type="number" min="0" step="0.5" value={price} onChange={(e)=>setPrice(e.target.value)}/></label></div><div className="row"><button type="button" className="secondary" disabled={busy} onClick={()=>void blockRange()}>חסימת זמן</button><button type="button" disabled={busy} onClick={()=>void openRange()}>פתיחת זמינות</button></div><fieldset><legend>זמינות שבועית קבועה ל־60 יום</legend><div className="weekday-checks">{DAYS.map((day,index)=><label key={day}><input type="checkbox" checked={weekdays.includes(index)} onChange={(e)=>setWeekdays((old)=>e.target.checked?[...old,index].sort() : old.filter((value)=>value!==index))}/>{day}</label>)}</div><div className="row"><label>מתאריך<input type="date" value={repeatFrom} onChange={(e)=>setRepeatFrom(e.target.value)}/></label><label>משעה<input type="time" value={repeatStart} onChange={(e)=>setRepeatStart(e.target.value)}/></label><label>עד שעה<input type="time" value={repeatEnd} onChange={(e)=>setRepeatEnd(e.target.value)}/></label><button type="button" disabled={busy} onClick={()=>void repeatWeekly()}>שמירת זמינות שבועית</button></div></fieldset></details>
    {error && <p className="error" role="alert">{error}</p>}{notice && <p className="success" role="status">{notice}</p>}
    <p className="caption">חלונות זמינות נקראים ונשמרים דרך מערכת החניה. בקשות ממתינות מוצגות, אך אינן חוסמות זמן בפני עצמן.</p>
  </section>;
}
