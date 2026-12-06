export type GeoErrorKind =
  | "permission_denied"
  | "position_unavailable"
  | "timeout"
  | "insecure_context"
  | "unsupported";

export interface GeoResult {
  lat: number;
  lon: number;
  accuracyM: number;
  timestamp: number;
}

export interface GeoError {
  kind: GeoErrorKind;
  message: string;
  code?: number;
}

export interface GeoDiagnostics {
  secureContext: boolean;
  geolocationAvailable: boolean;
  permission: "granted" | "denied" | "prompt" | "unknown";
  durationMs: number | null;
  errorKind: GeoErrorKind | null;
  errorCode: number | null;
  accuracyM: number | null;
}

export async function getGeoDiagnostics(): Promise<GeoDiagnostics> {
  let permission: GeoDiagnostics["permission"] = "unknown";
  try {
    if (navigator.permissions) {
      const status = await navigator.permissions.query({ name: "geolocation" });
      permission = status.state as GeoDiagnostics["permission"];
    }
  } catch {
    // Safari and embedded browsers may not expose the permission query.
  }
  return {
    secureContext: window.isSecureContext,
    geolocationAvailable: Boolean(navigator.geolocation),
    permission,
    durationMs: null,
    errorKind: null,
    errorCode: null,
    accuracyM: null,
  };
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
        reject({ kind, code: err.code, message: err.message } as GeoError);
      },
      { enableHighAccuracy: false, timeout: 30000, maximumAge: 60000 },
    );
  });
}

export function isGeoError(e: unknown): e is GeoError {
  return typeof e === "object" && e !== null && "kind" in e;
}
