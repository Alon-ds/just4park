import { he } from "../i18n/he";
import type { Routine } from "../types";
import { PLACES } from "./places";
import { jerusalemWeekday, localInputToUtcIso, toLocalInput } from "./time";

/** A routine proposed to the user for today. */
export interface Suggestion {
  /** The routine behind the suggestion. */
  routine: Routine;
  /** "YYYY-MM-DDTHH:mm" upcoming departure, Jerusalem wall clock (datetime-local value). */
  when: string;
  /** Departure time of day. */
  time: string;
  /** Display name of the destination. */
  destinationName: string;
}

/** Coordinate distance (degrees) within which a routine counts as being at a known place. */
const NEAR_DEG = 0.0015; // ~150 m: a routine saved from the places list matches that place

/** Human name of a routine destination: its label, else a matching known place, else generic. */
export function routineDestinationName(r: Routine): string {
  if (r.label.trim()) return `\u05dc${r.label.trim()}`;
  const place = PLACES.find(
    (p) => Math.abs(p.lat - r.destination_lat) < NEAR_DEG && Math.abs(p.lon - r.destination_lon) < NEAR_DEG,
  );
  return place ? `\u05dc${place.name}` : he.search.suggestion.defaultDest;
}

/**
 * Whether a routine matches today's weekday.
 * Uses days_of_week (v2) when present, falls back to day_of_week (legacy).
 */
function matchesToday(r: Routine, today: number): boolean {
  if (r.days_of_week && r.days_of_week.length > 0) {
    return r.days_of_week.includes(today);
  }
  return r.day_of_week === today;
}

/** How far ahead a routine can be suggested, in minutes. */
const SUGGESTION_WINDOW_MINUTES = 120;

/** "YYYY-MM-DD" plus one calendar day. Adding 24h to an instant is wrong around DST. */
function nextCalendarDate(datePart: string): string {
  const [y, m, d] = datePart.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10);
}

/**
 * The next enabled routine departing within two hours of elapsed time, on Asia/Jerusalem
 * dates. Crosses midnight: Saturday 23:30 can suggest a Sunday 00:15 departure.
 * Routines departing at the same instant are ordered by id.
 */
export function todaySuggestion(routines: Routine[], now: Date = new Date()): Suggestion | null {
  const today = jerusalemWeekday(now);
  const todayDate = toLocalInput(now).split("T")[0];
  const days = [
    { weekday: today, date: todayDate },
    { weekday: (today + 1) % 7, date: nextCalendarDate(todayDate) },
  ];
  const nowMinute = Math.floor(now.getTime() / 60_000);

  const candidates = routines
    .filter((r) => r.enabled)
    .flatMap((routine) => {
      const time = routine.departure_time.slice(0, 5);
      return days
        .filter((day) => matchesToday(routine, day.weekday))
        .map((day) => {
          const when = `${day.date}T${time}`;
          const minutesAway = Date.parse(localInputToUtcIso(when)) / 60_000 - nowMinute;
          return { routine, when, time, minutesAway };
        });
    })
    .filter((c) => c.minutesAway > 0 && c.minutesAway <= SUGGESTION_WINDOW_MINUTES)
    .sort((a, b) => a.minutesAway - b.minutesAway || a.routine.id.localeCompare(b.routine.id));

  const next = candidates[0];
  if (!next) return null;
  return {
    routine: next.routine,
    when: next.when,
    time: next.time,
    destinationName: routineDestinationName(next.routine),
  };
}
