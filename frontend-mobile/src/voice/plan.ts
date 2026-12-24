/**
 * Turns the server's closed-schema interpretation into one thing the app may do.
 * The model only proposes parameters; this file is the app-side allowlist: search, re-sort, or say something.
 * Booking, payment, cancellation and appeals have no branch here, so they can never run by voice.
 */
import type { VoiceInterpretation } from "../api/client.ts";
import { he } from "../i18n/he.ts";

export type VoiceSearch = {
  destinationText: string;
  durationMinutes: number;
  departAt: string | null;
  maxPricePerHour: number | null;
  privateOnly: boolean;
};

export type VoicePlan =
  | { kind: "search"; search: VoiceSearch; needsConfirmation: boolean; ignoredNotes: string[] }
  | { kind: "sort"; by: "price" | "distance" }
  | { kind: "read"; action: "first" | "next" | "previous" | "repeat" }
  | { kind: "navigate" }
  | { kind: "message"; message: string };

export const DEFAULT_DURATION_MINUTES = 120;

export function planFromInterpretation(i: VoiceInterpretation): VoicePlan {
  if (i.reason === "blocked_action") return { kind: "message", message: he.voice.blocked };
  if (i.reason === "model_unavailable") return { kind: "message", message: he.voice.unavailable };
  if (i.reason === "empty_transcript") return { kind: "message", message: he.voice.notHeard };

  if (i.intent === "refine_search" && i.follow_up === "cheaper") return { kind: "sort", by: "price" };
  if (i.intent === "refine_search" && i.follow_up === "closer") return { kind: "sort", by: "distance" };

  if (i.intent === "navigate") return { kind: "navigate" };
  const refersToResults = !i.destination_text?.trim(); // a spoken place always means a new search
  if (refersToResults && i.follow_up === "next") return { kind: "read", action: "next" };
  if (refersToResults && i.follow_up === "previous") return { kind: "read", action: "previous" };
  if (refersToResults && i.follow_up === "repeat") return { kind: "read", action: "repeat" };
  if (refersToResults && i.follow_up === "select_first") return { kind: "read", action: "first" };
  if (refersToResults && (i.intent === "read_results" || i.intent === "select_result")) return { kind: "read", action: "first" };

  if (i.intent === "search_parking" || i.intent === "refine_search") {
    const dest = i.destination_text?.trim();
    if (!dest) return { kind: "message", message: he.voice.needDestination };
    // The app cannot filter by these yet: never search silently, ask and say what will be ignored.
    const ignoredNotes: string[] = [];
    if (i.filters.includes("accessible")) ignoredNotes.push(he.voice.ignoredAccessible);
    if (i.filters.includes("covered")) ignoredNotes.push(he.voice.ignoredCovered);
    if (i.filters.includes("ev")) ignoredNotes.push(he.voice.ignoredEv);
    return {
      kind: "search",
      ignoredNotes,
      // A destination is searched by default, also when the model is unsure; it can be changed afterwards.
      needsConfirmation: ignoredNotes.length > 0,
      search: {
        destinationText: dest,
        durationMinutes: i.duration_minutes ?? DEFAULT_DURATION_MINUTES,
        departAt: i.start_at,
        maxPricePerHour: i.max_price_per_hour,
        privateOnly: i.filters.includes("private"),
      },
    };
  }
  return { kind: "message", message: he.voice.unsupported };
}

/** Lots whose hourly price (total for the stay / hours) is within the spoken budget. Unknown prices are not counted. */
export function countWithinBudget(
  lots: { price?: { total?: number } | null }[],
  durationMinutes: number,
  maxPerHour: number,
): number {
  const hours = Math.max(durationMinutes, 1) / 60;
  return lots.filter((l) => typeof l.price?.total === "number" && l.price.total / hours <= maxPerHour).length;
}
