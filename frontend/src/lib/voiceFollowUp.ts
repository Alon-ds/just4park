import { hasBlockedWord, normalizeTranscript } from "./voiceCommand";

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
