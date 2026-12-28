import * as Location from "expo-location";
import { TimeoutError, usableCoords, withTimeout, type Coords } from "./geo";

export type PositionProblem = "denied" | "timeout" | "unavailable";

export class PositionError extends Error {
  constructor(readonly problem: PositionProblem) {
    super(problem);
    this.name = "PositionError";
  }
}

const FIX_TIMEOUT_MS = 10_000;
const LAST_KNOWN_MAX_AGE_MS = 2 * 60_000;

/** The device's position now. Falls back to a recent known one only when a fresh fix takes too long. */
export async function getCurrentPosition(): Promise<Coords> {
  const permission = await Location.requestForegroundPermissionsAsync();
  if (!permission.granted) throw new PositionError("denied");
  try {
    const fix = await withTimeout(Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }), FIX_TIMEOUT_MS);
    const coords = usableCoords(fix.coords.latitude, fix.coords.longitude);
    if (!coords) throw new PositionError("unavailable");
    return coords;
  } catch (error) {
    if (error instanceof PositionError) throw error;
    if (error instanceof TimeoutError) {
      const known = await Location.getLastKnownPositionAsync({ maxAge: LAST_KNOWN_MAX_AGE_MS }).catch(() => null);
      const coords = known && usableCoords(known.coords.latitude, known.coords.longitude);
      if (coords) return coords;
      throw new PositionError("timeout");
    }
    throw new PositionError("unavailable");
  }
}
