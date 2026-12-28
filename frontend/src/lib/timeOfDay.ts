import { localInputToUtcIso, toLocalInput } from "./time";

// Drivers pick an hour; the search still needs a full date. These helpers add it.
// Local values are "YYYY-MM-DDTHH:mm" Jerusalem wall-clock strings, as in `time.ts`.

/** How far in the past (ms) a chosen time may be before it moves to tomorrow. */
const PAST_TOLERANCE_MS = 60_000;

/** "2026-12-23T22:05" -> "22:05" */
export function toTimeValue(localInput: string): string {
  return localInput.split("T")[1] ?? "";
}

/** The next calendar date. UTC is used only as a calendar, so clock changes cannot shift it. */
function nextDate(date: string): string {
  const [y, m, d] = date.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10);
}

/** Today at that time, or tomorrow when the moment is more than a minute in the past. */
export function departureFromTime(hhmm: string, now: Date): string {
  const today = toLocalInput(now).split("T")[0];
  const candidate = `${today}T${hhmm}`;
  const elapsed = now.getTime() - Date.parse(localInputToUtcIso(candidate));
  return elapsed > PAST_TOLERANCE_MS ? `${nextDate(today)}T${hhmm}` : candidate;
}

/** The first such time at or after the departure. An empty time stays empty so that the form can reject it. */
export function arrivalFromTime(hhmm: string, departureLocalInput: string): string {
  if (!hhmm) return "";
  const [date, departureTime] = departureLocalInput.split("T");
  return `${hhmm < departureTime ? nextDate(date) : date}T${hhmm}`;
}

/** True when the value falls on the calendar day after `relativeTo`. */
export function isNextDay(localInput: string, relativeTo: string): boolean {
  if (!localInput || !relativeTo) return false;
  return localInput.split("T")[0] === nextDate(relativeTo.split("T")[0]);
}
