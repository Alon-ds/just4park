import type { Lot } from "./types";

// Search results hold what the lot endpoint does not (price and travel times), so the detail screen reuses them.
const recent = new Map<string, Lot>();
const MAX_ENTRIES = 50;

export function rememberLots(lots: Lot[]): void {
  for (const lot of lots) {
    recent.delete(lot.id);
    recent.set(lot.id, lot);
  }
  while (recent.size > MAX_ENTRIES) {
    const oldest = recent.keys().next().value;
    if (oldest === undefined) break;
    recent.delete(oldest);
  }
}

export function recallLot(id: string): Lot | undefined {
  return recent.get(id);
}

export function clearLotCache(): void {
  recent.clear();
}
