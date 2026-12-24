import { he } from "../i18n/he";
import { isGeoError, type GeoResult } from "./geolocation";

/** The driver's current position as a search origin. The accuracy is shown only when the device reported one. */
export function originFromPosition(pos: GeoResult) {
  const accurate = Number.isFinite(pos.accuracyM);
  return {
    lat: pos.lat,
    lon: pos.lon,
    label: accurate ? he.origin.locatedAt(pos.accuracyM) : he.origin.currentLocation,
    fromGps: true,
    accuracyM: accurate ? pos.accuracyM : undefined,
  };
}

/** Short, actionable reason why the current position is missing. */
export function geoErrorLabel(err: unknown): string {
  const kind = isGeoError(err) ? err.kind : "position_unavailable";
  if (kind === "permission_denied") return he.origin.permissionDenied;
  if (kind === "timeout") return he.origin.timeout;
  if (kind === "insecure_context") return he.origin.insecure;
  return he.origin.unavailable;
}
