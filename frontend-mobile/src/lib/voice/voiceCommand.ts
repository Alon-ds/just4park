// GENERATED COPY of frontend/src/lib/voiceCommand.ts. Do not edit; run "npm run sync:voice" after changing the original.
import { PLACES, type Place } from "./places";

// Hebrew words are written as Unicode escapes (repo rule: English-only source files).
const STOP_WORDS = new Set<string>(["\u05ea\u05de\u05e6\u05d0", "\u05ea\u05de\u05e6\u05d0\u05d9", "\u05de\u05e6\u05d0", "\u05de\u05e6\u05d0\u05d9", "\u05dc\u05de\u05e6\u05d5\u05d0", "\u05d7\u05e4\u05e9", "\u05d7\u05e4\u05e9\u05d9", "\u05ea\u05d7\u05e4\u05e9", "\u05ea\u05d7\u05e4\u05e9\u05d9", "\u05d4\u05e6\u05d2", "\u05ea\u05e8\u05d0\u05d4", "\u05ea\u05df", "\u05dc\u05d9", "\u05d0\u05e0\u05d9", "\u05e8\u05d5\u05e6\u05d4", "\u05e6\u05e8\u05d9\u05da", "\u05e6\u05e8\u05d9\u05db\u05d4", "\u05d7\u05e0\u05d9\u05d4", "\u05d7\u05e0\u05d9\u05d9\u05d4", "\u05d7\u05e0\u05d9\u05d5\u05df", "\u05d7\u05e0\u05d9\u05d5\u05ea", "\u05dc\u05d7\u05e0\u05d5\u05ea", "\u05d1\u05d1\u05e7\u05e9\u05d4", "\u05dc\u05d9\u05d3", "\u05d1\u05e7\u05e8\u05d1\u05ea", "\u05d1\u05d0\u05d6\u05d5\u05e8", "\u05d1\u05e1\u05d1\u05d9\u05d1\u05ea", "\u05d1\u05e1\u05d1\u05d9\u05d1\u05d4", "\u05e2\u05dc", "\u05d9\u05d3", "\u05d0\u05ea", "\u05e9\u05dc", "\u05e7\u05e8\u05d5\u05d1", "\u05e7\u05e8\u05d5\u05d1\u05d4", "\u05d4\u05db\u05d9", "\u05de\u05e7\u05d5\u05dd", "find", "me", "a", "an", "the", "parking", "park", "spot", "place", "lot", "near", "in", "at", "to", "close", "next", "around", "by", "please", "i", "want", "need", "search", "for", "look", "looking", "show", "nearby", "of", "my"]);
const PARKING_WORDS = new Set<string>(["\u05d7\u05e0\u05d9\u05d4", "\u05d7\u05e0\u05d9\u05d9\u05d4", "\u05d7\u05e0\u05d9\u05d5\u05df", "\u05d7\u05e0\u05d9\u05d5\u05ea", "\u05dc\u05d7\u05e0\u05d5\u05ea", "parking", "park"]);
// Money-moving or irreversible actions are never run by voice; they are refused with an explanation.
const TRANSACTION_WORDS = new Set<string>(["\u05ea\u05e9\u05dc\u05d5\u05dd", "\u05e9\u05dc\u05dd", "\u05dc\u05e9\u05dc\u05dd", "\u05ea\u05e9\u05dc\u05dd", "\u05ea\u05e9\u05dc\u05de\u05d9", "\u05e9\u05dc\u05de\u05d9", "\u05d1\u05d9\u05d8\u05d5\u05dc", "\u05d1\u05d8\u05dc", "\u05d1\u05d8\u05dc\u05d9", "\u05dc\u05d1\u05d8\u05dc", "\u05d4\u05d6\u05de\u05df", "\u05d4\u05d6\u05de\u05d9\u05e0\u05d9", "\u05dc\u05d4\u05d6\u05de\u05d9\u05df", "\u05ea\u05d6\u05de\u05d9\u05df", "pay", "payment", "cancel", "book", "reserve", "purchase", "buy"]);
const BOOKING_WORDS = new Set<string>(["\u05d4\u05d6\u05de\u05e0\u05d5\u05ea", "bookings"]);
const NAVIGATE_WORDS = new Set<string>(["\u05e0\u05d5\u05d5\u05d8", "\u05ea\u05e0\u05d5\u05d5\u05d8", "\u05e0\u05d5\u05d5\u05d8\u05d9", "\u05ea\u05e0\u05d5\u05d5\u05d8\u05d9", "\u05e0\u05d9\u05d5\u05d5\u05d8", "navigate", "navigation", "directions"]);
const PRICE_WORDS = new Set<string>(["\u05de\u05d7\u05d9\u05e8", "price", "cost", "costs"]);
const CHEAP_WORDS = new Set<string>(["\u05d6\u05d5\u05dc", "\u05d6\u05d5\u05dc\u05d4", "\u05d6\u05d5\u05dc\u05d9\u05dd", "\u05d6\u05d5\u05dc\u05d5\u05ea", "cheaper", "cheap", "cheapest"]);
const EXPENSIVE_WORDS = new Set<string>(["\u05d9\u05e7\u05e8", "\u05d9\u05e7\u05e8\u05d4", "\u05d9\u05e7\u05e8\u05d9\u05dd"]);
const CLOSE_WORDS = new Set<string>(["\u05e7\u05e8\u05d5\u05d1", "\u05e7\u05e8\u05d5\u05d1\u05d4", "\u05e7\u05e8\u05d5\u05d1\u05d9\u05dd", "\u05e7\u05e8\u05d5\u05d1\u05d5\u05ea", "near", "close"]);
const CLOSER_WORDS = new Set<string>(["closer", "nearer", "nearest"]);
const MORE_WORDS = new Set<string>(["\u05d9\u05d5\u05ea\u05e8", "\u05d4\u05db\u05d9", "more", "most"]);
const FIRST_WORDS = new Set<string>(["\u05e8\u05d0\u05e9\u05d5\u05df", "\u05e8\u05d0\u05e9\u05d5\u05e0\u05d4", "first"]);
// Single-letter Hebrew prefixes (in, to, the, and, from, like). "that" is left out so "my" is not read as "me".
const PREFIX_LETTERS = "\u05d1\u05dc\u05d4\u05d5\u05de\u05db";

export type VoiceIntent =
  | "search_parking"
  | "sort_price"
  | "sort_distance"
  | "select_first"
  | "read_price"
  | "navigate"
  | "show_bookings"
  | "unsupported";
// "command" is a follow-up on the current search results (sort, select, price, navigate, bookings).
export type VoiceStatus = "matched" | "ambiguous" | "not_found" | "unsupported" | "command";

export interface VoicePlaceMatch {
  id: string;
  name: string;
  lat: number;
  lon: number;
  score: number;
}

export interface VoiceCommand {
  intent: VoiceIntent;
  language: "he" | "en" | "unknown";
  destination: string | null;
  status: VoiceStatus;
  matches: VoicePlaceMatch[];
  /** Why an unsupported command was refused: a money-moving action, or simply not understood. */
  reason: "transaction" | "unknown" | null;
}

const MAX_AMBIGUOUS_MATCHES = 5;
const FULL_SCORE = 1;
const PARTIAL_SCORE = 0.6;

function normalize(text: string): string {
  return text
    .toLocaleLowerCase()
    .replace(/[\u0591-\u05c7]/g, "") // Hebrew vowel and cantillation marks
    .replace(/[\u05f3\u05f4"'`.,!?;:()\u2013\u2014-]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function tokenize(text: string): string[] {
  const normalized = normalize(text);
  return normalized === "" ? [] : normalized.split(" ");
}

function detectLanguage(text: string): VoiceCommand["language"] {
  if (/[\u0590-\u05ff]/.test(text)) return "he";
  if (/[a-z]/i.test(text)) return "en";
  return "unknown";
}

function dropPrefix(token: string, known: (candidate: string) => boolean): string {
  if (known(token)) return token;
  if (token.length > 2 && PREFIX_LETTERS.includes(token[0]) && known(token.slice(1))) return token.slice(1);
  return token;
}

interface LabelIndex {
  place: Place;
  labels: string[][];
}

function buildIndex(places: Place[]): { index: LabelIndex[]; vocab: Set<string> } {
  const vocab = new Set<string>();
  const index = places.map((place) => {
    const labels = [place.name, ...(place.aliases ?? [])].map(tokenize).filter((t) => t.length > 0);
    labels.forEach((tokens) => tokens.forEach((t) => vocab.add(t)));
    return { place, labels };
  });
  return { index, vocab };
}

function containsSequence(haystack: string[], needle: string[]): boolean {
  for (let i = 0; i + needle.length <= haystack.length; i += 1) {
    if (needle.every((token, j) => haystack[i + j] === token)) return true;
  }
  return false;
}

/**
 * Turns a spoken sentence into a structured parking command. Only curated places are matched, so an
 * unknown destination is reported as not_found and never guessed.
 */
export function parseVoiceCommand(transcript: string, places: Place[] = PLACES): VoiceCommand {
  const language = detectLanguage(transcript);
  const { index, vocab } = buildIndex(places);
  const rawTokens = tokenize(transcript);
  const tokens = rawTokens.map((t) => dropPrefix(t, (c) => vocab.has(c)));

  const isStop = (token: string) =>
    STOP_WORDS.has(token) || (token.length > 1 && PREFIX_LETTERS.includes(token[0]) && STOP_WORDS.has(token.slice(1)));
  const destinationTokens = tokens.filter((t) => !isStop(t));

  const full: VoicePlaceMatch[] = [];
  const partial: VoicePlaceMatch[] = [];
  for (const { place, labels } of index) {
    const toMatch = (score: number): VoicePlaceMatch => ({
      id: place.id,
      name: place.name,
      lat: place.lat,
      lon: place.lon,
      score,
    });
    if (labels.some((label) => containsSequence(tokens, label))) {
      full.push(toMatch(FULL_SCORE));
    } else if (
      destinationTokens.length > 0 &&
      labels.some((label) => destinationTokens.every((t) => label.includes(t)))
    ) {
      partial.push(toMatch(PARTIAL_SCORE));
    }
  }
  const candidates = full.length > 0 ? full : partial;

  const has = (words: Set<string>) =>
    rawTokens.some(
      (t) => words.has(t) || (t.length > 1 && PREFIX_LETTERS.includes(t[0]) && words.has(t.slice(1))),
    );
  const base = { language, destination: null, matches: [] as VoicePlaceMatch[], reason: null };

  if (has(TRANSACTION_WORDS)) {
    return { ...base, intent: "unsupported", status: "unsupported", reason: "transaction" };
  }
  if (has(BOOKING_WORDS)) return { ...base, intent: "show_bookings", status: "command" };

  // A named place wins: "find cheaper parking near Sarona" is a new search, not a follow-up.
  if (full.length === 0) {
    const followUp = detectFollowUp(has);
    if (followUp) return { ...base, intent: followUp, status: "command" };
  }

  const hasParkingWord = has(PARKING_WORDS);
  if (!hasParkingWord && candidates.length === 0) {
    return { ...base, intent: "unsupported", status: "unsupported", reason: "unknown" };
  }

  if (candidates.length === 1) {
    return { ...base, intent: "search_parking", destination: candidates[0].name, status: "matched", matches: candidates };
  }
  if (candidates.length > 1) {
    return { ...base, intent: "search_parking", status: "ambiguous", matches: candidates.slice(0, MAX_AMBIGUOUS_MATCHES) };
  }
  return {
    ...base,
    intent: "search_parking",
    destination: destinationTokens.length > 0 ? destinationTokens.join(" ") : null,
    status: "not_found",
  };
}

type FollowUpIntent = Exclude<VoiceIntent, "search_parking" | "unsupported" | "show_bookings">;

function detectFollowUp(has: (words: Set<string>) => boolean): FollowUpIntent | null {
  if (has(NAVIGATE_WORDS) || (has(new Set(["\u05e7\u05d7", "\u05e7\u05d7\u05d9"])) && has(new Set(["\u05d0\u05d5\u05ea\u05d9"])))) {
    return "navigate";
  }
  const asksHowMuch =
    (has(new Set(["\u05db\u05de\u05d4"])) && has(new Set(["\u05e2\u05d5\u05dc\u05d4", "\u05e2\u05d5\u05dc\u05d9\u05dd"]))) ||
    (has(new Set(["how"])) && has(new Set(["much"])));
  if (has(PRICE_WORDS) || asksHowMuch) return "read_price";
  if (has(CHEAP_WORDS) || (has(new Set(["\u05e4\u05d7\u05d5\u05ea"])) && has(EXPENSIVE_WORDS))) return "sort_price";
  if ((has(MORE_WORDS) && has(CLOSE_WORDS)) || has(CLOSER_WORDS)) return "sort_distance";
  if (has(FIRST_WORDS)) return "select_first";
  return null;
}
