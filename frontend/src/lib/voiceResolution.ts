import type { VoiceResolution } from "../api/services";
import type { Place } from "./places";
import { voiceHe } from "./voice";
import { isPlainWord, normalizeTranscript, skeleton } from "./voiceCommand";

export type PlacePoint = Pick<Place, "name" | "lat" | "lon">;

export interface ChosenPlace {
  place: PlacePoint;
  /** What to tell the driver when this is not exactly what they said. */
  note: string | null;
  /** Other places of the same name, for "not this one?". */
  alternatives: PlacePoint[];
  /** A city was named and this place is in another one: the only case that waits for a yes. */
  mustAsk: boolean;
}

/** Whether something that was said is missing from the label, so that it may be another place. */
function isAnotherPlace(said: string, label: string): boolean {
  const known = new Set(normalizeTranscript(label).split(" ").map(skeleton));
  return normalizeTranscript(said).split(" ").some((word) => {
    if (!word || isPlainWord(word) || known.has(skeleton(word))) return false;
    return !(word.length > 3 && /^[בלמהוש]/.test(word) && known.has(skeleton(word.slice(1))));
  });
}

/** The place the server chose for the words, or null when it did not find one. It is used by default. */
export function chosenPlace(r: VoiceResolution, said: string): ChosenPlace | null {
  if (r.status !== "resolved" || !r.label || r.latitude === null || r.longitude === null) return null;
  let spoken: string | null = null;
  if (r.source === "snapped") spoken = r.spoken_as !== r.label ? r.spoken_as : null;
  else if (r.confidence === "low" && isAnotherPlace(said, r.label)) spoken = said;
  return {
    place: { name: r.label, lat: r.latitude, lon: r.longitude },
    note: spoken ? voiceHe.snapped(spoken, r.label) : null,
    alternatives: r.candidates.map((c) => ({ name: c.label, lat: c.latitude, lon: c.longitude })),
    mustAsk: r.confirm_recommended === true,
  };
}
