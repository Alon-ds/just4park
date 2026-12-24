const TIME_ZONE = "Asia/Jerusalem";

const dayFormat = new Intl.DateTimeFormat("he-IL", { day: "numeric", month: "short", timeZone: TIME_ZONE });
const dayYearFormat = new Intl.DateTimeFormat("he-IL", { day: "numeric", month: "short", year: "numeric", timeZone: TIME_ZONE });
const timeFormat = new Intl.DateTimeFormat("he-IL", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: TIME_ZONE });

function valid(iso: string): Date | null {
  const date = new Date(iso);
  return Number.isFinite(date.getTime()) ? date : null;
}

/** "20 בדצמ׳, 08:00 – 16:00" in Israel time; "from – to" with both dates when the stay crosses midnight. */
export function formatStay(startIso: string, endIso: string): string {
  const start = valid(startIso);
  const end = valid(endIso);
  if (!start || !end) return "—";
  const sameDay = dayYearFormat.format(start) === dayYearFormat.format(end);
  return sameDay
    ? `${dayFormat.format(start)}, ${timeFormat.format(start)} – ${timeFormat.format(end)}`
    : `${dayFormat.format(start)} ${timeFormat.format(start)} – ${dayFormat.format(end)} ${timeFormat.format(end)}`;
}

/** A plain date such as 2026-11-28 or a timestamp, shown with the year. */
export function formatDate(iso: string): string {
  const date = valid(iso);
  return date ? dayYearFormat.format(date) : "—";
}

export function formatShekels(amount: number | null): string {
  if (amount === null) return "—";
  return `${Number.isInteger(amount) ? amount : amount.toFixed(2)} ₪`;
}
