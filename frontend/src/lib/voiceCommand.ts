import { PLACES, type Place } from "./places";

// Hebrew words are written as Unicode escapes (repo rule: English-only source files).
const STOP_WORDS = new Set<string>(["\u05ea\u05de\u05e6\u05d0", "\u05ea\u05de\u05e6\u05d0\u05d9", "\u05de\u05e6\u05d0", "\u05de\u05e6\u05d0\u05d9", "\u05dc\u05de\u05e6\u05d5\u05d0", "\u05d7\u05e4\u05e9", "\u05d7\u05e4\u05e9\u05d9", "\u05ea\u05d7\u05e4\u05e9", "\u05ea\u05d7\u05e4\u05e9\u05d9", "\u05d4\u05e6\u05d2", "\u05ea\u05e8\u05d0\u05d4", "\u05ea\u05df", "\u05dc\u05d9", "\u05d0\u05e0\u05d9", "\u05e8\u05d5\u05e6\u05d4", "\u05e6\u05e8\u05d9\u05da", "\u05e6\u05e8\u05d9\u05db\u05d4", "\u05d7\u05e0\u05d9\u05d4", "\u05d7\u05e0\u05d9\u05d9\u05d4", "\u05d7\u05e0\u05d9\u05d5\u05df", "\u05d7\u05e0\u05d9\u05d5\u05ea", "\u05dc\u05d7\u05e0\u05d5\u05ea", "\u05d1\u05d1\u05e7\u05e9\u05d4", "\u05dc\u05d9\u05d3", "\u05d1\u05e7\u05e8\u05d1\u05ea", "\u05d1\u05d0\u05d6\u05d5\u05e8", "\u05d1\u05e1\u05d1\u05d9\u05d1\u05ea", "\u05d1\u05e1\u05d1\u05d9\u05d1\u05d4", "\u05e2\u05dc", "\u05d9\u05d3", "\u05d0\u05ea", "\u05e9\u05dc", "\u05e7\u05e8\u05d5\u05d1", "\u05e7\u05e8\u05d5\u05d1\u05d4", "\u05d4\u05db\u05d9", "\u05de\u05e7\u05d5\u05dd", "find", "me", "a", "an", "the", "parking", "park", "spot", "place", "lot", "near", "in", "at", "to", "close", "next", "around", "by", "please", "i", "want", "need", "search", "for", "look", "looking", "show", "nearby", "of", "my"]);
const PARKING_WORDS = new Set<string>(["\u05d7\u05e0\u05d9\u05d4", "\u05d7\u05e0\u05d9\u05d9\u05d4", "\u05d7\u05e0\u05d9\u05d5\u05df", "\u05d7\u05e0\u05d9\u05d5\u05ea", "\u05dc\u05d7\u05e0\u05d5\u05ea", "parking", "park"]);
const UNSUPPORTED_WORDS = new Set<string>(["\u05d4\u05d6\u05de\u05e0\u05d5\u05ea", "\u05d4\u05d4\u05d6\u05de\u05e0\u05d5\u05ea", "\u05d4\u05d6\u05de\u05e0\u05d4", "\u05ea\u05e9\u05dc\u05d5\u05dd", "\u05e9\u05dc\u05dd", "\u05dc\u05e9\u05dc\u05dd", "\u05ea\u05e9\u05dc\u05dd", "\u05d1\u05d9\u05d8\u05d5\u05dc", "\u05d1\u05d8\u05dc", "bookings", "booking", "pay", "payment", "cancel"]);
// Single-letter Hebrew prefixes (in, to, the, and, from, like). "that" is left out so "my" is not read as "me".
const PREFIX_LETTERS = "\u05d1\u05dc\u05d4\u05d5\u05de\u05db";

export type VoiceIntent = "search_parking" | "unsupported";
export type VoiceStatus = "matched" | "ambiguous" | "not_found" | "unsupported";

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

  const hasParkingWord = rawTokens.some(
    (t) => PARKING_WORDS.has(t) || (t.length > 1 && PREFIX_LETTERS.includes(t[0]) && PARKING_WORDS.has(t.slice(1))),
  );
  const hasUnsupportedWord = rawTokens.some((t) => UNSUPPORTED_WORDS.has(t));
  if (!hasParkingWord && (candidates.length === 0 || hasUnsupportedWord)) {
    return { intent: "unsupported", language, destination: null, status: "unsupported", matches: [] };
  }

  if (candidates.length === 1) {
    return { intent: "search_parking", language, destination: candidates[0].name, status: "matched", matches: candidates };
  }
  if (candidates.length > 1) {
    const matches = candidates.slice(0, MAX_AMBIGUOUS_MATCHES);
    return { intent: "search_parking", language, destination: null, status: "ambiguous", matches };
  }
  return {
    intent: "search_parking",
    language,
    destination: destinationTokens.length > 0 ? destinationTokens.join(" ") : null,
    status: "not_found",
    matches: [],
  };
}
