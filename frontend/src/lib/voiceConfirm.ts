import { hasBlockedWord, normalizeTranscript } from "./voiceCommand";

export type SpokenAnswer = "yes" | "no" | "next" | "repeat" | null;

const YES = /^(כן|בטח|אוקיי|אוקי|נכון|יאללה|סבבה|yes|yeah|ok|okay|sure)$/;
const NO = /^(לא|לא תודה|עצור|בטל|no|stop|nope)$/;
const NEXT = /^(הבא|הבאה|הלאה|next)$/;
const REPEAT = /^(חזור|שוב|תחזור|תחזור על זה|repeat|again)$/;

/** Short spoken answers to a confirmation question. Anything longer is not an answer. */
export function parseSpokenAnswer(transcript: string): SpokenAnswer {
  const t = normalizeTranscript(transcript);
  if (!t || t.split(" ").length > 3) return null;
  // "בטל" means "no" only as an answer to a question; a booking cancel is never reachable here.
  if (hasBlockedWord(t.split(" ")) && !NO.test(t)) return null;
  if (YES.test(t)) return "yes";
  if (NO.test(t)) return "no";
  if (NEXT.test(t)) return "next";
  if (REPEAT.test(t)) return "repeat";
  return null;
}
