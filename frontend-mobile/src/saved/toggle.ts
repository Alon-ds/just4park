import type { SavedLot } from "@/api/types";

export type SavedLotInput = Omit<SavedLot, "savedAt">;
export type ToggleResult = "saved" | "removed" | "limit" | "failed" | "busy";

export interface SavedDeps {
  save: (lotId: string) => Promise<unknown>;
  remove: (lotId: string) => Promise<unknown>;
}

export const isSavedId = (list: SavedLot[], lotId: string): boolean => list.some((item) => item.lotId === lotId);

/** Newest first, and a lot is never listed twice. */
export function withSaved(list: SavedLot[], lot: SavedLotInput, now: Date = new Date()): SavedLot[] {
  return [{ ...lot, savedAt: now.toISOString() }, ...list.filter((item) => item.lotId !== lot.lotId)];
}

export const withoutSaved = (list: SavedLot[], lotId: string): SavedLot[] => list.filter((item) => item.lotId !== lotId);

/**
 * Flips a lot's saved state. The list changes at once and is put back if the server refuses, so the
 * bookmark reacts immediately but never shows a save the server does not have. One change per lot at a time.
 */
export async function toggleSaved(
  deps: SavedDeps,
  state: { get: () => SavedLot[]; set: (next: SavedLot[]) => void; inFlight: Set<string> },
  lot: SavedLotInput,
): Promise<ToggleResult> {
  if (state.inFlight.has(lot.lotId)) return "busy";
  state.inFlight.add(lot.lotId);
  const before = state.get();
  const wasSaved = isSavedId(before, lot.lotId);
  state.set(wasSaved ? withoutSaved(before, lot.lotId) : withSaved(before, lot));
  try {
    await (wasSaved ? deps.remove(lot.lotId) : deps.save(lot.lotId));
    return wasSaved ? "removed" : "saved";
  } catch (error) {
    state.set(before);
    return (error as { code?: string } | null)?.code === "SAVED_LOT_LIMIT" ? "limit" : "failed";
  } finally {
    state.inFlight.delete(lot.lotId);
  }
}
