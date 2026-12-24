import { errorCode } from "../api/client";

export type ToggleResult = "saved" | "removed" | "limit" | "failed" | "busy";

export interface SavedDeps {
  save: (lotId: string) => Promise<unknown>;
  remove: (lotId: string) => Promise<unknown>;
}

export interface SavedState {
  get: () => ReadonlySet<string>;
  set: (next: ReadonlySet<string>) => void;
  inFlight: Set<string>;
}

/**
 * Flips a lot's saved state. The set changes at once and is put back if the server refuses, so the
 * button reacts immediately but never shows a save the server does not have. One change per lot at a time.
 */
export async function toggleSavedId(deps: SavedDeps, state: SavedState, lotId: string): Promise<ToggleResult> {
  if (state.inFlight.has(lotId)) return "busy";
  state.inFlight.add(lotId);
  const before = state.get();
  const wasSaved = before.has(lotId);
  const next = new Set(before);
  if (wasSaved) next.delete(lotId);
  else next.add(lotId);
  state.set(next);
  try {
    await (wasSaved ? deps.remove(lotId) : deps.save(lotId));
    return wasSaved ? "removed" : "saved";
  } catch (error) {
    state.set(before);
    return errorCode(error) === "SAVED_LOT_LIMIT" ? "limit" : "failed";
  } finally {
    state.inFlight.delete(lotId);
  }
}
