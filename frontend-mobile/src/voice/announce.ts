/** What to say about a server-resolved destination, and whether to ask before searching. Pure. */
import type { VoiceResolution } from "../api/client.ts";
import { he } from "../i18n/he.ts";

export function announceResolution(r: VoiceResolution): { message: string; needsConfirmation: boolean } {
  switch (r.status) {
    case "out_of_area":
      return { message: he.voice.outOfArea, needsConfirmation: false };
    case "not_found":
      return { message: he.voice.notFound, needsConfirmation: false };
    case "ambiguous": // only an older server; the current one chooses by itself
      return { message: he.voice.searching(r.candidates[0]?.label ?? r.label ?? ""), needsConfirmation: false };
    case "resolved": {
      const label = r.label ?? "";
      if (r.confirm_recommended) return { message: he.voice.confirmAsk(label), needsConfirmation: true };
      if (r.source === "snapped" && r.spoken_as) return { message: he.voice.snapped(r.spoken_as, label), needsConfirmation: false };
      return { message: he.voice.searching(label), needsConfirmation: false };
    }
  }
}

/** Whether to say the choice aloud: it is not simply the place the driver named. */
export function isWorthSaying(r: VoiceResolution): boolean {
  return r.source === "snapped" || r.confidence === "low";
}

/**
 * What to do with a server result. A place that was found is searched by default, whatever the confidence.
 * The server recommends a question only for a place in another city than the one that was named.
 */
export function decideAfterResolve(r: VoiceResolution, alreadyConfirmedResolved: boolean): "stop" | "ask" | "search" {
  if (r.status === "out_of_area" || r.status === "not_found") return "stop";
  return r.confirm_recommended && !alreadyConfirmedResolved ? "ask" : "search";
}

/** The yes/no question for a place, followed by one line per requested filter the app cannot honour yet. */
export function confirmPrompt(place: string, ignoredNotes: string[]): string {
  return [he.voice.confirmAsk(place), ...ignoredNotes].join(". ");
}
