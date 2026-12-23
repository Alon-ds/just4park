/**
 * Turns the server's closed-schema interpretation into one thing the app may do.
 * The model only proposes parameters; this file is the app-side allowlist: search, re-sort, or say something.
 * Booking, payment, cancellation and appeals have no branch here, so they can never run by voice.
 */
import type { VoiceInterpretation } from "@/api/client";
import { he } from "@/i18n/he";

export type VoiceSearch = {
  destinationText: string;
  durationMinutes: number;
  departAt: string | null;
  maxPricePerHour: number | null;
  privateOnly: boolean;
};

export type VoicePlan =
  | { kind: "search"; search: VoiceSearch; needsConfirmation: boolean }
  | { kind: "sort"; by: "price" | "distance" }
  | { kind: "message"; message: string };

export const DEFAULT_DURATION_MINUTES = 120;

export function planFromInterpretation(i: VoiceInterpretation): VoicePlan {
  if (i.reason === "blocked_action") return { kind: "message", message: he.voice.blocked };
  if (i.reason === "model_unavailable") return { kind: "message", message: he.voice.unavailable };
  if (i.reason === "empty_transcript") return { kind: "message", message: he.voice.notHeard };

  if (i.intent === "refine_search" && i.follow_up === "cheaper") return { kind: "sort", by: "price" };
  if (i.intent === "refine_search" && i.follow_up === "closer") return { kind: "sort", by: "distance" };

  if (i.intent === "search_parking" || i.intent === "refine_search") {
    const dest = i.destination_text?.trim();
    if (!dest) return { kind: "message", message: he.voice.needDestination };
    return {
      kind: "search",
      needsConfirmation: i.needs_confirmation || i.confidence === "low",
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
