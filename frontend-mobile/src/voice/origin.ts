export type LatLng = { lat: number; lng: number };

/** A previous position older than this is not trusted for driving data. */
export const ORIGIN_MAX_AGE_MS = 120_000;
/** How long a recording waits for a fresh position before searching without it. */
export const ORIGIN_TIMEOUT_MS = 4_000;

/** Fresh fix wins; otherwise keep the previous one only while it is young enough. */
export function pickOrigin(
  fresh: LatLng | null,
  previous: LatLng | null,
  previousAgeMs: number,
): { origin: LatLng | null; stale: boolean } {
  if (fresh) return { origin: fresh, stale: false };
  if (previous && previousAgeMs < ORIGIN_MAX_AGE_MS) return { origin: previous, stale: false };
  return { origin: null, stale: true };
}

/** The position as the destination resolver takes it. It only chooses between places of the same name. */
export function nearPoint(origin: LatLng | null): { lat: number; lon: number } | undefined {
  return origin ? { lat: origin.lat, lon: origin.lng } : undefined;
}
