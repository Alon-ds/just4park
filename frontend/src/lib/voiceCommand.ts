import { PLACES, type Place } from "./places";

/** Why a spoken command could not be turned into a search. */
export type ParseFailureReason =
  | "empty_transcript"
  | "unsupported_intent"
  | "unknown_destination"
  | "ambiguous_destination";

/** Result of parsing a command: a parking search for a known place, or the reason it failed. */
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

/** Words that mean the user is asking about parking. */
const PARKING_WORDS = new Set([
  "חניה", "חנייה", "חניון", "חניות", "חניונים", "לחנות", "parking", "park", "lot", "lots", "garage", "spot",
]);
/** Words that ask for an action (book, pay, cancel, appeal); such commands are never run by voice. */
// Anything that is not a plain search must never be treated as one, even if it mentions parking.
const BLOCKED_WORDS = new Set([
  "הזמן", "תזמין", "הזמנה", "בטל", "תבטל", "ביטול", "שלם", "תשלם", "תשלום", "ערעור", "ערער",
  "book", "reserve", "pay", "cancel", "refund", "appeal", "delete",
]);
/** Polite or filler words that say nothing about the destination ("please", "find me"). */
const FILLER_WORDS = new Set([
  "תמצא", "תמצאי", "מצא", "מצאי", "לי", "לנו", "אני", "רוצה", "צריך", "צריכה", "חפש", "תחפש", "תחפשי", "לחפש",
  "בבקשה", "את", "איזה", "משהו", "אפשר", "תראה", "הראה",
  "find", "me", "a", "an", "the", "search", "for", "please", "i", "need", "want", "show", "to", "some",
]);
// Words that introduce the destination. Checked on whole tokens only.
/** Word sequences that introduce the destination ("near", "next to"). */
const MARKERS: string[][] = [
  ["ליד"], ["על", "יד"], ["מול"], ["סמוך"], ["בסמוך"], ["בקרבת"], ["באזור"], ["near"], ["around"], ["by"], ["in"], ["at"],
  ["next", "to"], ["close", "to"], ["close", "by"],
];

/** True when the tokens ask for booking, payment, cancellation or an appeal. Never executed by voice. */
export function hasBlockedWord(tokens: string[]): boolean {
  return tokens.some((t) => BLOCKED_WORDS.has(t));
}

/** Normalizes text for matching: drops niqqud, quotes and punctuation, lower-cases, trims spaces. */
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

/** "he" when the text contains Hebrew letters, otherwise "en". */
function detectLanguage(text: string): "he" | "en" {
  return /[\u0590-\u05ff]/.test(text) ? "he" : "en";
}

/** Position where `seq` appears in `tokens` as consecutive words, or -1. */
function indexOfSequence(tokens: string[], seq: string[]): number {
  for (let i = 0; i + seq.length <= tokens.length; i++) {
    if (seq.every((word, j) => tokens[i + j] === word)) return i;
  }
  return -1;
}

/** Where the first word that introduces a destination is, and where the destination itself starts. */
function findMarker(tokens: string[]): { at: number; end: number } | null {
  let best = -1;
  let bestLen = 0;
  for (const marker of MARKERS) {
    const at = indexOfSequence(tokens, marker);
    if (at >= 0 && (best < 0 || at < best)) {
      best = at;
      bestLen = marker.length;
    }
  }
  return best >= 0 ? { at: best, end: best + bestLen } : null;
}

/** What follows that word, or everything when there is none. */
function afterMarker(tokens: string[]): string[] {
  return tokens.slice(findMarker(tokens)?.end ?? 0);
}

/** The words before the one that introduces the destination. The local rules do not look at them. */
export function wordsBeforeDestination(transcript: string): string[] {
  const tokens = normalizeTranscript(transcript).split(" ").filter(Boolean);
  return tokens.slice(0, findMarker(tokens)?.at ?? 0);
}

/** The words after the destination marker, without parking and filler words. */
function extractDestination(tokens: string[]): string {
  return afterMarker(tokens).filter((t) => !PARKING_WORDS.has(t) && !FILLER_WORDS.has(t)).join(" ");
}

/** True when `needle` appears in `haystack` as consecutive words. */
function containsSequence(haystack: string[], needle: string[]): boolean {
  return needle.length > 0 && indexOfSequence(haystack, needle) >= 0;
}

/**
 * Hebrew can be spelled with or without the vowel letters י and ו ("דיזנגוף" / "דיזינגוף"), and a transcriber
 * picks either. Matching compares this consonant skeleton, so both spellings meet. Non-Hebrew words are untouched.
 */
export function skeleton(token: string): string {
  if (!/[\u05d0-\u05ea]/.test(token)) return token;
  const stripped = token.replace(/[יו]/g, "");
  // "לכיכר" is pronounced "le-khikar" and transcribed as "לחיכר"; "חיכר" is not a word of its own.
  if (stripped === "חכר") return "ככר";
  return stripped.length > 0 ? stripped : token;
}

/** Applies `skeleton` to every word. */
const skeletonTokens = (tokens: string[]) => tokens.map(skeleton);

// Words around a destination that say nothing about which place it is.
// "I'm driving to ...". "בדרך" is not here, because it is also "on the road": see isOnTheWay.
/** Words that say the user is driving somewhere ("I'm going to"). */
const DRIVING_WORDS = new Set([
  "נוסע", "נוסעת", "נוסעים", "נוסעות", "ניסע", "הולך", "הולכת", "הולכים", "הולכות", "נלך",
  "קח", "קחי", "תקח", "תיקח", "תקחי", "תיקחי", "אותי", "אותנו", "בוא", "בואי", "בואו", "אנחנו",
]);
// With the house number of the landmark these add nothing: "רחוב הברזל 20". Without it they name the street.
/** Words that mean "street". */
const STREET_WORDS = new Set(["רחוב", "street", "st"]);
/** Every word that does not help to identify a place. */
const NEUTRAL_WORDS = new Set([...PARKING_WORDS, ...FILLER_WORDS, ...DRIVING_WORDS, ...MARKERS.flat(), "של", "על", "of", "on"]);
// Kinds of place that people add to a landmark although its name does not have them.
/** Place-type words people add to a landmark although they are not in its name. */
const FITTING_KINDS: Record<string, string[]> = {
  azrieli: ["קניון", "הקניון", "מגדל", "מגדלי", "mall", "tower", "towers"],
  habima: ["כיכר", "ככר", "square"],
  hatachana: ["מתחם"],
  ichilov: ["החולים"],
  "ramat-aviv-mall": ["הקניון"],
  sarona: ["מתחם", "שוק", "מרקט", "market"],
};
// The only parts of a name that stand for the whole landmark. Any other part is looked up: "בגין" is usually the
// road and not the park, and "יפו" is not only its port.
/** Short names that are enough to mean the whole landmark. */
const SHORT_NAMES: Record<string, string[]> = {
  dizengoff: ["דיזנגוף", "dizengoff"],
  habima: ["הבימה"],
  carmel: ["הכרמל"],
  "expo-tel-aviv": ["אקספו", "expo"],
  blumfield: ["bloomfield"],
};
// In normalized text, where ת"א is "תא" and a Hebrew hyphen may join the words around it.
/** Matches "Tel Aviv" in its spellings, which says nothing about which place is meant. */
const HOME_CITY =
  /תל ?אביב( ?יפו)?(?![\p{L}\p{N}])|(?<![\p{L}\p{N}])[במל]?תא(?![\p{L}\p{N}])|(?<![\p{L}\p{N}])tel ?aviv( (yafo|jaffa))?(?![\p{L}\p{N}])/gu;

/** Words around a destination that say nothing about which place is meant. */
export function isNeutralWord(word: string): boolean {
  return NEUTRAL_WORDS.has(word);
}

/** Neutral, or a kind of street: missing from an address it does not make it another place. */
export function isPlainWord(word: string): boolean {
  return NEUTRAL_WORDS.has(word) || /^[בלמ]?רחוב$/.test(word) || STREET_WORDS.has(word);
}

/** "ליד", "near": what follows is a place. */
export function hasDestinationMarker(tokens: string[]): boolean {
  return MARKERS.some((marker) => indexOfSequence(tokens, marker) >= 0);
}

/** A name of a known place, split into normalized words; `short` marks a short name. */
type Labeled = { place: Place; tokens: string[]; short: boolean };

/** Builds a `Labeled` entry for one name of a place. */
const toLabel = (place: Place, label: string, short: boolean): Labeled => ({
  place, short, tokens: skeletonTokens(normalizeTranscript(label).split(" ").filter(Boolean)),
});

/** Every full and short name of every known place, ready for matching. */
const LABELS: Labeled[] = PLACES.flatMap((place) => [
  ...[place.name, ...(place.aliases ?? [])].map((label) => toLabel(place, label, false)),
  ...(SHORT_NAMES[place.id] ?? []).map((label) => toLabel(place, label, true)),
]);

// Beside a label of the landmark these add nothing new: "איכילוב בית חולים", "קניון עזריאלי".
/** For each place, the words that belong to it and so do not make a match worse. */
const OWN_WORDS = new Map(PLACES.map((place) => [
  place.id,
  new Set([
    ...LABELS.filter((l) => l.place.id === place.id).flatMap((l) => l.tokens),
    ...skeletonTokens(FITTING_KINDS[place.id] ?? []),
  ]),
]));

/** The distinct places among the labels. */
function uniquePlaces(items: Labeled[]): Place[] {
  return [...new Map(items.map((i) => [i.place.id, i.place])).values()];
}

/** Which of the words say Tel Aviv, with any attached prefix letter. */
function homeCityPositions(words: string[]): Set<number> {
  const said = [...words.join(" ").matchAll(HOME_CITY)].map((m) => [m.index, m.index + m[0].length]);
  const positions = new Set<number>();
  let start = 0;
  words.forEach((word, i) => {
    const end = start + word.length;
    if (said.some(([from, to]) => start < to && end > from)) positions.add(i);
    start = end + 1;
  });
  return positions;
}

/** The label is in the words, and every other word is neutral or belongs to the place. */
function names(label: Labeled, words: string[], neutral: Set<number>): boolean {
  const tokens = skeletonTokens(words);
  const own = OWN_WORDS.get(label.place.id)!;
  const n = label.tokens.length;
  const hasOwnNumber = tokens.some((token) => /^\d+[א-תa-z]?$/.test(token) && own.has(token));
  const isNeutral = (j: number) => neutral.has(j) || (hasOwnNumber && STREET_WORDS.has(words[j]));
  return tokens.some((_, at) =>
    label.tokens.every((token, k) => tokens[at + k] === token)
    && tokens.every((token, j) => (j >= at && j < at + n) || isNeutral(j) || own.has(token)));
}

/** "בדרך לשרונה" is on the way to Sarona, but "בדרך יפו" is a road. */
function isOnTheWay(words: string[], i: number): boolean {
  return words[i] === "בדרך" && (words[i + 1]?.startsWith("ל") ?? false);
}

/** True when the word at `i` is filler, or the "on the way to" phrase. */
const isFiller = (words: string[], i: number) => NEUTRAL_WORDS.has(words[i]) || isOnTheWay(words, i);

/** True when the words say the user is driving (driving words or "on the way to"). */
function isDriving(words: string[]): boolean {
  return words.some((word, i) => DRIVING_WORDS.has(word) || isOnTheWay(words, i));
}

/** The words as said and without filler, each also without a letter attached to the first ("בשרונה", "לנמל"). */
function variantsOf(said: string[]): string[][] {
  const variants = [said, said.filter((_, i) => !isFiller(said, i))];
  // "אני נוסע משרונה" says where the drive starts.
  const attached = isDriving(said) ? /^[בל]/ : /^[בלמ]/;
  for (const words of [...variants]) {
    if (words[0]?.length > 3 && attached.test(words[0])) variants.push([words[0].slice(1), ...words.slice(1)]);
  }
  return variants.filter((words) => words.length > 0);
}

/** A matched known place; "medium" confidence means only a short name matched. */
type KnownPlace = { place: Place; confidence: "high" | "medium" };

/** The matched place when the labels name exactly one place, otherwise null. */
function single(found: Labeled[]): KnownPlace | null {
  if (uniquePlaces(found).length !== 1) return null;
  return { place: found[0].place, confidence: found.every((l) => l.short) ? "medium" : "high" };
}

/**
 * The one curated place the words name, or null when they name none, several or something else.
 *
 * The result may be used without asking, so every word must belong to the place: "עזריאלי חולון" is another mall
 * and "רחוב גורדון" is a street, not the beach. "medium" is a short name ("דיזנגוף"). The server follows the same
 * rules (services/ai_service/voice/landmarks.py), and both are tested against matcher_cases.json: change them together.
 */
function matchKnownPlace(said: string[]): KnownPlace | null {
  const variants = variantsOf(said);
  // The words as said come first: "park" is a parking word, and also part of "Menachem Begin Park".
  for (const words of variants) {
    const wanted = skeletonTokens(words).join(" ");
    const exact = LABELS.filter((l) => l.tokens.join(" ") === wanted);
    if (exact.length > 0) return single(exact);
  }
  for (const words of variants) {
    const neutral = homeCityPositions(words);
    words.forEach((_, i) => { if (isFiller(words, i)) neutral.add(i); });
    const named = LABELS.filter((l) => names(l, words, neutral));
    if (named.length > 0) return single(named);
  }
  return null;
}

/** Curated places that share a name with the words. Good enough to offer, never to apply. */
function similarPlaces(dest: string): { places: Place[]; isPartOfName: boolean } {
  const variants = variantsOf(dest.split(" ").filter(Boolean)).map(skeletonTokens);
  for (const tokens of variants) {
    const contained = LABELS.filter((l) => containsSequence(tokens, l.tokens));
    if (contained.length > 0) {
      const longest = Math.max(...contained.map((l) => l.tokens.length));
      return { places: uniquePlaces(contained.filter((l) => l.tokens.length === longest)), isPartOfName: false };
    }
    // Too short is noise.
    const partial = dest.length >= 3 ? uniquePlaces(LABELS.filter((l) => containsSequence(l.tokens, tokens))) : [];
    if (partial.length > 0) return { places: partial, isPartOfName: true };
  }
  return { places: [], isPartOfName: false };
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
  const blocked = hasBlockedWord(tokens);
  // "אני נוסע לכיכר דיזנגוף" asks for parking there, when every word of it is understood.
  const drivesToKnownPlace = !mentionsParking && !blocked && isDriving(tokens) && matchKnownPlace(tokens) !== null;
  if (blocked || !(mentionsParking || drivesToKnownPlace)) return { ok: false, reason: "unsupported_intent", transcript, language };

  const destination = extractDestination(tokens);
  if (!destination) return { ok: false, reason: "unknown_destination", transcript, language };

  const match = matchKnownPlace(afterMarker(tokens));
  if (match) {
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
  const { places, isPartOfName } = similarPlaces(destination);
  // "תל אביב" is in several names. One similar name is only a suggestion: the words may mean another place.
  const isAmbiguous = isPartOfName && places.length > 1;
  return {
    ok: false, reason: isAmbiguous ? "ambiguous_destination" : "unknown_destination", transcript, language,
    destination_text: destination, ...(places.length > 0 ? { candidates: places } : {}),
  };
}

/** The destination part of typed text: a parking phrase is dropped, a plain address is kept as typed. */
export function typedDestinationText(text: string): string {
  const tokens = normalizeTranscript(text).split(" ").filter(Boolean);
  if (hasBlockedWord(tokens)) return "";
  const asksForParking = tokens.some((t) => PARKING_WORDS.has(t)) || MARKERS[0][0] === tokens[0];
  return asksForParking ? extractDestination(tokens) : text.trim();
}

/**
 * A typed destination that means exactly one curated place, or null. Coordinates only ever come from `PLACES`.
 * "high" is a full name or alias; "medium" is a short name ("דיזנגוף"), which may still be the start of another one.
 */
export function resolveTypedDestination(text: string): KnownPlace | null {
  const tokens = normalizeTranscript(text).split(" ").filter(Boolean);
  if (tokens.length === 0 || hasBlockedWord(tokens)) return null;
  return matchKnownPlace(tokens);
}

/** Curated places that share a name with the typed text. Offered for a click only, never applied. */
export function relatedPlaces(text: string): Place[] {
  const tokens = normalizeTranscript(text).split(" ").filter(Boolean);
  if (hasBlockedWord(tokens)) return [];
  return similarPlaces(extractDestination(tokens)).places;
}
