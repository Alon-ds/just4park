import { hasBlockedWord, hasDestinationMarker, isNeutralWord, normalizeTranscript, relatedPlaces } from "./voiceCommand";

export type FollowUpIntent =
  | "select_first"
  | "ask_price"
  | "sort_cheaper"
  | "sort_closer"
  | "navigate"
  | "show_private"
  | "open_bookings";

// Allowlist only. Order matters: the first matching rule wins.
const RULES: Array<[FollowUpIntent, RegExp]> = [
  ["open_bookings", /(הזמנות|bookings)/],
  ["show_private", /(פרטי|פרטיים|פרטיות|private)/],
  ["navigate", /(נווט|ניווט|לנווט|navigate|take me)/],
  ["select_first", /((בחר|תבחר|סמן|select|choose).*(ראשון|הראשונה|first))/],
  ["ask_price", /(מחיר|עולה|עלות|how much|price|cost)/],
  ["sort_cheaper", /(זול יותר|יותר זול|הכי זול|זולה|cheaper|cheapest)/],
  ["sort_closer", /(קרוב יותר|יותר קרוב|הכי קרוב|closer|nearest)/],
];

/**
 * Maps a transcript to a follow-up on the current results, or null. Anything that asks to book,
 * pay, cancel or appeal is rejected outright: those are never reachable by voice alone.
 */
export function parseFollowUp(transcript: string): FollowUpIntent | null {
  const normalized = normalizeTranscript(transcript);
  if (!normalized || hasBlockedWord(normalized.split(" "))) return null;
  for (const [intent, pattern] of RULES) {
    if (pattern.test(normalized)) return intent;
  }
  return null;
}

export type SortPreference = "price" | "distance";

/** The order a search was asked for: "the cheapest parking near X". Only "near X" is not an order. */
export function sortPreference(transcript: string): SortPreference | null {
  const normalized = normalizeTranscript(transcript);
  if (/(^| )(ה?זול|cheap)/.test(normalized)) return "price";
  return /((הכי|יותר) קרוב|קרוב\S* (יותר|ביותר)|closer|closest|nearest)/.test(normalized) ? "distance" : null;
}

const DRIVING = /(נוסע|נוסעת|נוסעים|ניסע|הולך|הולכת|הולכים|נלך|בדרך ל|קח אותי|קחי אותי|תיקח אותי|driving|going|heading|on my way|take me)/;

// Words of a follow-up, of the results on screen and of driving there. None of them is a place.
const FOLLOW_UP_WORDS = new Set([
  "הזמנות", "פרטי", "פרטית", "פרטיים", "פרטיות", "נווט", "ניווט", "לנווט", "תנווט", "בחר", "תבחר", "סמן", "ראשון", "ראשונה",
  "מחיר", "עולה", "עלות", "זול", "זולה", "זולים", "זולות", "קרוב", "קרובה", "קרובים", "קרובות", "יותר", "הכי", "כמה", "מה",
  "איפה", "איפו", "הצג", "תציג", "שלי", "שלו", "שלה", "שלהם", "זה", "זאת", "זו", "שם", "לשם", "אותי", "אליי", "אלי", "אותו",
  "עכשיו", "שעה", "שעות", "שעתיים", "שלוש", "ארבע", "now", "hour", "hours", "per",
  "אותה", "רק", "גם", "עם", "יש", "יעד", "נוסע", "נוסעת", "נוסעים", "ניסע", "בדרך", "קח", "קחי", "תיקח", "בוא",
  "bookings", "private", "navigate", "take", "select", "choose", "first", "how", "much", "price", "cost", "cheaper",
  "cheapest", "closer", "closest", "nearest", "is", "it", "its", "what", "whats", "one", "ones", "options", "results", "my", "there",
  "this", "that", "those", "only", "more", "does", "driving", "going", "heading", "way", "im", "lets", "go", "destination",
]);

/** A word of a request that names no place, such as "cheapest" or "for three hours". */
export function belongsToFollowUp(word: string): boolean {
  const known = (w: string) => isNeutralWord(w) || FOLLOW_UP_WORDS.has(w);
  return known(word) || (word.length > 3 && /^[הולבשמ]/.test(word) && known(word.slice(1)));
}

/**
 * Whether the request names a place of its own, so that it is not about the results on screen.
 * "named": a driving phrase, "near" or a known name with it. "maybe": only words that a follow-up does not need.
 */
export function placeSignal(transcript: string): "none" | "maybe" | "named" {
  const normalized = normalizeTranscript(transcript);
  const tokens = normalized.split(" ").filter(Boolean);
  const others = tokens.filter((word) => !belongsToFollowUp(word));
  if (others.length === 0) return "none";
  const isNamed = DRIVING.test(normalized) || hasDestinationMarker(tokens) || relatedPlaces(others.join(" ")).length > 0;
  return isNamed ? "named" : "maybe";
}
