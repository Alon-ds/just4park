// All times are stored and sent as UTC ISO strings and displayed in Asia/Jerusalem.
/** Time zone used for all displayed times. */
export const TZ = "Asia/Jerusalem";

/** Formatter for short Hebrew date and time. */
const dateTimeFmt = new Intl.DateTimeFormat("he-IL", {
  timeZone: TZ,
  dateStyle: "short",
  timeStyle: "short",
});

/** Formats a UTC ISO time as a short Hebrew date and time in Jerusalem. */
export function formatDateTime(iso: string): string {
  return dateTimeFmt.format(new Date(iso));
}

/** Formatter that splits an instant into Jerusalem date and time parts. */
const partsFmt = new Intl.DateTimeFormat("en-CA", {
  timeZone: TZ,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** Returns the Jerusalem year, month, day, hour and minute of an instant, by part name. */
function zonedParts(date: Date): Record<string, string> {
  return Object.fromEntries(partsFmt.formatToParts(date).map((p) => [p.type, p.value]));
}

/** UTC instant -> "YYYY-MM-DDTHH:mm" wall-clock time in Jerusalem (for datetime-local inputs). */
export function toLocalInput(date: Date): string {
  const p = zonedParts(date);
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

/** "YYYY-MM-DDTHH:mm" wall-clock time in Jerusalem -> UTC ISO string. */
export function localInputToUtcIso(value: string): string {
  const [datePart, timePart] = value.split("T");
  const [y, mo, d] = datePart.split("-").map(Number);
  const [h, mi] = timePart.split(":").map(Number);
  const asUtc = Date.UTC(y, mo - 1, d, h, mi);
  // Find the offset of Jerusalem at that instant (iterate once to handle DST edges).
  let guess = asUtc;
  for (let i = 0; i < 2; i++) {
    const p = zonedParts(new Date(guess));
    const shown = Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute);
    guess += asUtc - shown;
  }
  return new Date(guess).toISOString();
}

/** Formatter for the short weekday name in Jerusalem. */
const weekdayFmt = new Intl.DateTimeFormat("en-US", { timeZone: TZ, weekday: "short" });
/** Weekday names in the order Sunday to Saturday (index = weekday number). */
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

/** Weekday in Jerusalem, 0 = Sunday ... 6 = Saturday (the routine convention). */
export function jerusalemWeekday(date: Date): number {
  return WEEKDAYS.indexOf(weekdayFmt.format(date));
}

/** Formats milliseconds as m:ss for a countdown (never below 0:00). */
export function formatCountdown(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}
