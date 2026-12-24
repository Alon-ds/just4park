/** Short spoken answers to a confirmation question. Anything longer than three words is not an answer. */
export type SpokenAnswer = "yes" | "no" | null;

const YES = /^(כן|בטח|אוקיי|אוקי|נכון|יאללה|סבבה|yes|yeah|ok|okay|sure)$/;
const NO = /^(לא|לא תודה|עצור|בטל|no|stop|nope)$/;

export function parseSpokenAnswer(transcript: string): SpokenAnswer {
  const t = transcript.replace(/[^\p{L}\p{N}\s]/gu, " ").replace(/\s+/g, " ").trim().toLowerCase();
  if (!t || t.split(" ").length > 3) return null;
  if (YES.test(t)) return "yes";
  if (NO.test(t)) return "no";
  return null;
}
