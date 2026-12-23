/** Deep copy without any `input` field (the 422 envelope echoes what the user sent). */
export function sanitizeForLog(body: unknown): unknown {
  if (Array.isArray(body)) return body.map(sanitizeForLog);
  if (body && typeof body === "object") {
    return Object.fromEntries(
      Object.entries(body as Record<string, unknown>)
        .filter(([k]) => k !== "input")
        .map(([k, v]) => [k, sanitizeForLog(v)]),
    );
  }
  return body;
}
