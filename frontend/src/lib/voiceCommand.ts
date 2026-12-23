import { PLACES, type Place } from "./places";

export type ParseFailureReason =
  | "empty_transcript"
  | "unsupported_intent"
  | "unknown_destination"
  | "ambiguous_destination";

export type VoiceCommandResult =
  | {
      ok: true;
      intent: "search_parking";
      destination_label: string;
      place_id: string;
      latitude: number;
      longitude: number;
      language: "he" | "en";
      confidence: "high" | "medium";
      transcript: string;
    }
  | {
      ok: false;
      reason: ParseFailureReason;
      transcript: string;
      language: "he" | "en";
      /** What was heard as the destination, to prefill an editable field. */
      destination_text?: string;
      /** Places the user may have meant (ambiguous or near-miss). */
      candidates?: Place[];
    };

const PARKING_WORDS = new Set([
  "חניה", "חנייה", "חניון", "חניות", "חניונים", "לחנות", "parking", "park", "lot", "lots", "garage", "spot",
]);
// Anything that is not a plain search must never be treated as one, even if it mentions parking.
const BLOCKED_WORDS = new Set([
  "הזמן", "תזמין", "הזמנה", "בטל", "תבטל", "ביטול", "שלם", "תשלם", "תשלום", "ערעור", "ערער",
  "book", "reserve", "pay", "cancel", "refund", "appeal", "delete",
]);
const FILLER_WORDS = new Set([
  "תמצא", "תמצאי", "מצא", "מצאי", "לי", "לנו", "אני", "רוצה", "צריך", "צריכה", "חפש", "תחפש", "תחפשי", "לחפש",
  "בבקשה", "את", "איזה", "משהו", "אפשר", "תראה", "הראה",
  "find", "me", "a", "an", "the", "search", "for", "please", "i", "need", "want", "show", "to", "some",
]);
// Words that introduce the destination. Checked on whole tokens only.
const MARKERS: string[][] = [
  ["ליד"], ["בקרבת"], ["באזור"], ["near"], ["around"], ["by"], ["in"], ["at"],
  ["next", "to"], ["close", "to"], ["close", "by"],
];

/** True when the tokens ask for booking, payment, cancellation or an appeal. Never executed by voice. */
export function hasBlockedWord(tokens: string[]): boolean {
  return tokens.some((t) => BLOCKED_WORDS.has(t));
}

export function normalizeTranscript(text: string): string {
  return text
    .normalize("NFKC")
    .replace(/[\u0591-\u05c7]/g, "") // niqqud and cantillation
    .replace(/[\u05f3\u05f4'’"“”]/g, "") // geresh, gershayim, quotes
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .toLocaleLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

function detectLanguage(text: string): "he" | "en" {
  return /[\u0590-\u05ff]/.test(text) ? "he" : "en";
}

function indexOfSequence(tokens: string[], seq: string[]): number {
  for (let i = 0; i + seq.length <= tokens.length; i++) {
    if (seq.every((word, j) => tokens[i + j] === word)) return i;
  }
  return -1;
}

function extractDestination(tokens: string[]): string {
  let rest = tokens;
  let best = -1;
  let bestLen = 0;
  for (const marker of MARKERS) {
    const at = indexOfSequence(tokens, marker);
    if (at >= 0 && (best < 0 || at < best)) {
      best = at;
      bestLen = marker.length;
    }
  }
  if (best >= 0) rest = tokens.slice(best + bestLen);
  return rest.filter((t) => !PARKING_WORDS.has(t) && !FILLER_WORDS.has(t)).join(" ");
}

function containsSequence(haystack: string[], needle: string[]): boolean {
  return needle.length > 0 && indexOfSequence(haystack, needle) >= 0;
}

/**
 * Hebrew can be spelled with or without the vowel letters י and ו ("דיזנגוף" / "דיזינגוף"), and a transcriber
 * picks either. Matching compares this consonant skeleton, so both spellings meet. Non-Hebrew words are untouched.
 */
function skeleton(token: string): string {
  if (!/[\u05d0-\u05ea]/.test(token)) return token;
  const stripped = token.replace(/[יו]/g, "");
  // "לכיכר" is pronounced "le-khikar" and transcribed as "לחיכר"; "חיכר" is not a word of its own.
  if (stripped === "חכר") return "ככר";
  return stripped.length > 0 ? stripped : token;
}

const skeletonTokens = (tokens: string[]) => tokens.map(skeleton);

type Labeled = { place: Place; tokens: string[] };

const LABELS: Labeled[] = PLACES.flatMap((place) =>
  [place.name, ...(place.aliases ?? [])].map((label) => ({
    place,
    tokens: skeletonTokens(normalizeTranscript(label).split(" ").filter(Boolean)),
  })),
);

function uniquePlaces(items: Labeled[]): Place[] {
  return [...new Map(items.map((i) => [i.place.id, i.place])).values()];
}

type Match =
  | { kind: "match"; place: Place; confidence: "high" | "medium" }
  | { kind: "ambiguous"; candidates: Place[] }
  | { kind: "none" };

function matchOne(dest: string): Match {
  const tokens = skeletonTokens(dest.split(" ").filter(Boolean));
  if (tokens.length === 0) return { kind: "none" };

  const exact = LABELS.filter((l) => l.tokens.join(" ") === tokens.join(" "));
  const exactPlaces = uniquePlaces(exact);
  if (exactPlaces.length === 1) return { kind: "match", place: exactPlaces[0], confidence: "high" };
  if (exactPlaces.length > 1) return { kind: "ambiguous", candidates: exactPlaces };

  // The spoken text contains a full known label ("כיכר רבין בבקשה" style leftovers).
  const contained = LABELS.filter((l) => containsSequence(tokens, l.tokens));
  if (contained.length > 0) {
    const longest = Math.max(...contained.map((l) => l.tokens.length));
    const places = uniquePlaces(contained.filter((l) => l.tokens.length === longest));
    if (places.length === 1) return { kind: "match", place: places[0], confidence: "high" };
    return { kind: "ambiguous", candidates: places };
  }

  // The spoken text is part of a label ("דיזנגוף" for "כיכר דיזנגוף"). Too short is noise.
  if (dest.length >= 3) {
    const partial = uniquePlaces(LABELS.filter((l) => containsSequence(l.tokens, tokens)));
    if (partial.length === 1) return { kind: "match", place: partial[0], confidence: "medium" };
    if (partial.length > 1) return { kind: "ambiguous", candidates: partial };
  }
  return { kind: "none" };
}

function matchDestination(dest: string): Match {
  const direct = matchOne(dest);
  if (direct.kind !== "none") return direct;
  // Hebrew attaches ב/ל/מ to the next word ("בשרונה", "לנמל").
  const tokens = dest.split(" ");
  if (/^[בלמ]/.test(tokens[0]) && tokens[0].length > 3) {
    return matchOne([tokens[0].slice(1), ...tokens.slice(1)].join(" "));
  }
  return { kind: "none" };
}

/**
 * Turns a transcript into a parking search for a KNOWN place, or explains why it cannot.
 * Coordinates only ever come from `PLACES`; nothing is geocoded or guessed.
 */
export function parseVoiceCommand(transcript: string): VoiceCommandResult {
  const language = detectLanguage(transcript);
  const normalized = normalizeTranscript(transcript);
  if (!normalized) return { ok: false, reason: "empty_transcript", transcript, language };

  const tokens = normalized.split(" ");
  const mentionsParking = tokens.some((t) => PARKING_WORDS.has(t));
  const blocked = tokens.some((t) => BLOCKED_WORDS.has(t));
  if (!mentionsParking || blocked) return { ok: false, reason: "unsupported_intent", transcript, language };

  const destination = extractDestination(tokens);
  if (!destination) return { ok: false, reason: "unknown_destination", transcript, language };

  const match = matchDestination(destination);
  if (match.kind === "match") {
    return {
      ok: true,
      intent: "search_parking",
      destination_label: match.place.name,
      place_id: match.place.id,
      latitude: match.place.lat,
      longitude: match.place.lon,
      language,
      confidence: match.confidence,
      transcript,
    };
  }
  if (match.kind === "ambiguous") {
    return {
      ok: false, reason: "ambiguous_destination", transcript, language,
      destination_text: destination, candidates: match.candidates,
    };
  }
  return { ok: false, reason: "unknown_destination", transcript, language, destination_text: destination };
}

// Kinds of places. Alone they do not name one, even when a single curated place happens to use the word,
// and a driver who pauses after "פארק" is usually still typing.
const CATEGORY_WORDS = new Set([
  "כיכר", "שוק", "נמל", "תיאטרון", "תחנה", "חוף", "בית", "חולים", "מרכז", "מסחרי", "שדרות", "רחוב", "אצטדיון", "היכל",
  "קניון", "אוניברסיטת", "פארק", "רמת", "square", "theater", "market", "port", "station", "hospital", "center", "beach",
  "stadium", "arena", "mall", "university", "park",
]);

/** The destination part of typed text: a parking phrase is dropped, a plain address is kept as typed. */
export function typedDestinationText(text: string): string {
  const tokens = normalizeTranscript(text).split(" ").filter(Boolean);
  if (hasBlockedWord(tokens)) return "";
  const asksForParking = tokens.some((t) => PARKING_WORDS.has(t)) || MARKERS[0][0] === tokens[0];
  return asksForParking ? extractDestination(tokens) : text.trim();
}

const STREET_WORDS = new Set(["רחוב", "רח", "שדרות", "שד", "דרך", "street", "st", "boulevard", "road"]);

/** Words before "near" that are neither a parking request nor filler: "רמת גן ליד עזריאלי". */
function hasWordsBeforeMarker(tokens: string[]): boolean {
  const at = Math.min(...MARKERS.map((m) => indexOfSequence(tokens, m)).filter((i) => i >= 0), tokens.length);
  return at < tokens.length && tokens.slice(0, at).some((t) => !PARKING_WORDS.has(t) && !FILLER_WORDS.has(t));
}

/**
 * A typed destination that means exactly one curated place, or null. Coordinates only ever come from `PLACES`.
 *
 * Stricter than the voice rules, because the result is applied without asking: every word must belong to the
 * place. "עזריאלי חולון" is another city and "רחוב גורדון" is a street, not the beach. "high" is a full name or
 * alias; "medium" is a part of one name ("דיזנגוף").
 */
export function resolveTypedDestination(text: string): { place: Place; confidence: "high" | "medium" } | null {
  const tokens = normalizeTranscript(text).split(" ").filter(Boolean);
  if (tokens.length === 0 || hasBlockedWord(tokens)) return null;

  // The text as typed comes first: "park" is both a parking word and part of "Menachem Begin Park".
  const variants = [tokens];
  if (!hasWordsBeforeMarker(tokens)) variants.push(extractDestination(tokens).split(" ").filter(Boolean));
  for (const words of [...variants]) {
    // Hebrew attaches ב/ל/מ to the next word ("בשרונה", "לנמל").
    if (words[0]?.length > 3 && /^[בלמ]/.test(words[0])) variants.push([words[0].slice(1), ...words.slice(1)]);
  }

  for (const words of variants) {
    const wanted = skeletonTokens(words).join(" ");
    const full = uniquePlaces(LABELS.filter((l) => l.tokens.join(" ") === wanted));
    if (full.length > 0) return full.length === 1 ? { place: full[0], confidence: "high" } : null;
  }
  // A street is never satisfied by a landmark that only shares its name.
  if (variants.some((words) => STREET_WORDS.has(words[0]))) return null;
  for (const words of variants) {
    if (words.join(" ").length < 3 || words.every((w) => CATEGORY_WORDS.has(w))) continue;
    const partial = uniquePlaces(LABELS.filter((l) => containsSequence(l.tokens, skeletonTokens(words))));
    if (partial.length > 0) return partial.length === 1 ? { place: partial[0], confidence: "medium" } : null;
  }
  return null;
}

/** Curated places that share a name with the typed text. Offered for a click only, never applied. */
export function relatedPlaces(text: string): Place[] {
  const tokens = normalizeTranscript(text).split(" ").filter(Boolean);
  if (hasBlockedWord(tokens)) return [];
  const match = matchDestination(extractDestination(tokens));
  return match.kind === "match" ? [match.place] : match.kind === "ambiguous" ? match.candidates : [];
}
