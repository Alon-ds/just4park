/** What to say about a server-resolved destination, and whether to ask before searching. Pure. */
import type { VoiceResolution } from "../api/client.ts";
import { he } from "../i18n/he.ts";

export function announceResolution(r: VoiceResolution): { message: string; needsConfirmation: boolean } {
  switch (r.status) {
    case "out_of_area":
      return { message: he.voice.outOfArea, needsConfirmation: false };
    case "not_found":
      return { message: he.voice.notFound, needsConfirmation: false };
    case "ambiguous":
      return { message: he.voice.confirmAsk(r.candidates[0]?.label ?? r.label ?? ""), needsConfirmation: true };
    case "resolved": {
      const label = r.label ?? "";
      if (r.confidence === "low") return { message: he.voice.confirmAsk(label), needsConfirmation: true };
      if (r.source === "snapped" && r.spoken_as) return { message: he.voice.snapped(r.spoken_as, label), needsConfirmation: false };
      return { message: he.voice.searching(label), needsConfirmation: false };
    }
  }
}

/** What to do with a server result. Only a "yes" to the resolved place itself may skip the question for low confidence. */
export function decideAfterResolve(r: VoiceResolution, alreadyConfirmedResolved: boolean): "stop" | "ask" | "search" {
  if (r.status === "out_of_area" || r.status === "not_found") return "stop";
  if (r.status === "ambiguous") return "ask";
  if (alreadyConfirmedResolved) return "search";
  return r.confidence === "low" ? "ask" : "search";
}

/** The yes/no question for a place, followed by one line per requested filter the app cannot honour yet. */
export function confirmPrompt(place: string, ignoredNotes: string[]): string {
  return [he.voice.confirmAsk(place), ...ignoredNotes].join(". ");
}
