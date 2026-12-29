/**
 * Saved locations stored in localStorage.
 * Stored locally in this browser — not synced to the server.
 * "home" and "work" are well-known slots; additional entries use arbitrary string keys.
 */

/** A place the user saved in this browser. */
export interface SavedLocation {
  key: string; // "home" | "work" | uuid
  name: string;
  lat: number;
  lon: number;
  address: string;
}

/** localStorage key that holds the saved locations. */
const STORAGE_KEY = "j4p_saved_locations";

/** Reads the saved locations from localStorage; returns [] when missing, corrupt or unavailable. */
function load(): SavedLocation[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (x): x is SavedLocation =>
        typeof x === "object" &&
        x !== null &&
        typeof x.key === "string" &&
        typeof x.name === "string" &&
        typeof x.lat === "number" &&
        typeof x.lon === "number" &&
        typeof x.address === "string",
    );
  } catch {
    return [];
  }
}

/** Writes the saved locations to localStorage; failures are ignored. */
function save(locations: SavedLocation[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(locations));
  } catch {
    /* storage unavailable — silent */
  }
}

/** Returns all saved locations. */
export function listSavedLocations(): SavedLocation[] {
  return load();
}

/** Returns the saved location with the given key, or null. */
export function getSavedLocation(key: string): SavedLocation | null {
  return load().find((l) => l.key === key) ?? null;
}

/** Adds the location, replacing any existing one with the same key. */
export function upsertSavedLocation(loc: SavedLocation): void {
  const existing = load().filter((l) => l.key !== loc.key);
  save([...existing, loc]);
}

/** Removes the saved location with the given key. */
export function deleteSavedLocation(key: string): void {
  save(load().filter((l) => l.key !== key));
}

/** Creates a unique key for a new saved location (a UUID when the browser supports it). */
export function newLocationKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `loc-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}
