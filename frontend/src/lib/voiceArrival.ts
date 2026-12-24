import { localInputToUtcIso, toLocalInput } from "./time";
import { arrivalFromTime, toTimeValue } from "./timeOfDay";

export type SpokenArrival =
  | { kind: "now" }
  /** `arrivalAt` is a Jerusalem wall-clock value, as in the search form. */
  | { kind: "at"; arrivalAt: string }
  | { kind: "unsupported" };

const NOW_TOLERANCE_MS = 10 * 60_000;

/**
 * The search form shows only an hour, which means the first such hour from now. A spoken time that this cannot
 * express (another day, the past, a date the model made up) is unsupported: searching for it would silently
 * search another day.
 */
export function spokenArrival(iso: string, now: Date): SpokenArrival {
  const isLocal = /T\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(iso);
  const time = Date.parse(isLocal ? localInputToUtcIso(iso.slice(0, 16)) : iso);
  if (!Number.isFinite(time)) return { kind: "unsupported" };
  if (Math.abs(time - now.getTime()) <= NOW_TOLERANCE_MS) return { kind: "now" };
  const arrivalAt = toLocalInput(new Date(time));
  return arrivalFromTime(toTimeValue(arrivalAt), toLocalInput(now)) === arrivalAt
    ? { kind: "at", arrivalAt }
    : { kind: "unsupported" };
}
