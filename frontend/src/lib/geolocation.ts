/** Why getting the position failed. */
export type GeoErrorKind =
  | "permission_denied"
  | "position_unavailable"
  | "timeout"
  | "insecure_context"
  | "unsupported";

/** A position fix from the browser. */
export interface GeoResult {
  lat: number;
  lon: number;
  /** Accuracy radius in metres. */
  accuracyM: number;
  /** When the fix was taken (ms since epoch). */
  timestamp: number;
}

/** The error shape thrown by the helpers in this file. */
export interface GeoError {
  kind: GeoErrorKind;
  message: string;
}

/** Returns coords or throws GeoError. Never throws raw GeolocationPositionError. */
export async function getCurrentPosition(): Promise<GeoResult> {
  if (!window.isSecureContext) {
    throw { kind: "insecure_context", message: "insecure context" } as GeoError;
  }
  if (!navigator.geolocation) {
    throw { kind: "unsupported", message: "no geolocation API" } as GeoError;
  }
  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(
      (pos) =>
        resolve({
          lat: pos.coords.latitude,
          lon: pos.coords.longitude,
          accuracyM: pos.coords.accuracy,
          timestamp: pos.timestamp,
        }),
      (err) => {
        const kind: GeoErrorKind =
          err.code === 1 ? "permission_denied" : err.code === 2 ? "position_unavailable" : "timeout";
        reject({ kind, message: err.message } as GeoError);
      },
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 60000 },
    );
  });
}

/** Type guard: true when `e` is a GeoError thrown by these helpers. */
export function isGeoError(e: unknown): e is GeoError {
  return typeof e === "object" && e !== null && "kind" in e;
}

/**
 * Like `getCurrentPosition`, but tries up to `maxAttempts` times. A denied permission or an
 * insecure page is not retried, since another attempt cannot succeed.
 */
export async function getCurrentPositionWithRetry(maxAttempts = 2): Promise<GeoResult> {
  let lastError: GeoError | undefined;
  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    try {
      return await getCurrentPosition();
    } catch (err) {
      lastError = err as GeoError;
      if (lastError.kind === "permission_denied" || lastError.kind === "insecure_context") {
        throw lastError;
      }
    }
  }
  throw lastError!;
}

/** Current geolocation permission ("granted", "denied", "prompt"), or "unknown" when it cannot be read. */
export async function queryPermission(): Promise<"granted" | "denied" | "prompt" | "unknown"> {
  try {
    if (!navigator.permissions) return "unknown";
    const status = await navigator.permissions.query({ name: "geolocation" });
    return status.state as "granted" | "denied" | "prompt";
  } catch {
    return "unknown";
  }
}
