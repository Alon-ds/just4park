/**
 * Shekel amount typed by the user -> integer agorot, or null for no limit.
 * Digits beyond agorot are truncated so a budget is never raised.
 */
export function shekelsToAgorot(value: string): number | null {
  if (value === "") return null;
  const decimal = /^(\d*)(?:\.(\d*))?$/.exec(value);
  if (!decimal) return Math.floor(Number(value) * 100); // exponent or sign notation
  return Number(decimal[1]) * 100 + Number((decimal[2] ?? "").padEnd(2, "0").slice(0, 2));
}
