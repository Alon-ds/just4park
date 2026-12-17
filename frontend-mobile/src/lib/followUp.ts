import type { Lot } from "@/api/types";
import { he } from "@/i18n/he";
import type { VoiceCommand } from "@/lib/voice/voiceCommand";
import { formatShekels } from "@/lib/format";

export type SortKey = "recommended" | "price" | "availability" | "distance";

export type FollowUpAction =
  | { kind: "navigate"; label: string; lat: number; lng: number }
  | { kind: "bookings"; label: string };

export interface FollowUpPlan {
  message: string;
  sort?: SortKey;
  selectLotId?: string;
  /** Leaving the app or the screen is never done by voice alone; the user taps this. */
  action?: FollowUpAction;
}

// "approximately" in Hebrew: the letter kaf and a maqaf.
const APPROXIMATELY = "\u05db\u05be";

function priceText(lot: Lot): string | null {
  const total = lot.price?.total;
  if (typeof total !== "number") return null;
  return `${lot.price?.isEstimated ? APPROXIMATELY : ""}${formatShekels(total)}`;
}

/**
 * Decides what a follow-up command does to the lots on the map screen. `lots` is the list as it is
 * shown, so "the first lot" is the first one the driver sees. Pure: the screen applies the plan.
 */
export function planFollowUp(command: VoiceCommand, lots: Lot[], selectedId: string | null): FollowUpPlan {
  const text = he.voice.followUp;
  if (command.intent === "show_bookings") {
    return { message: text.bookings, action: { kind: "bookings", label: text.bookingsAction } };
  }
  if (lots.length === 0) return { message: text.noResults };
  const selected = lots.find((lot) => lot.id === selectedId) ?? null;

  switch (command.intent) {
    case "sort_price":
      return { message: text.sortedByPrice, sort: "price" };
    case "sort_distance":
      return { message: text.sortedByDistance, sort: "distance" };
    case "select_first":
      return { message: text.selectedFirst(lots[0].name), selectLotId: lots[0].id };
    case "read_price": {
      if (!selected) return { message: text.noSelection };
      const price = priceText(selected);
      return { message: price ? text.price(selected.name, price) : text.priceUnknown(selected.name) };
    }
    case "navigate":
      return selected
        ? {
            message: text.navigateReady(selected.name),
            action: { kind: "navigate", label: text.navigateAction, lat: selected.lat, lng: selected.lng },
          }
        : { message: text.noSelection };
    default:
      return { message: he.voice.commandUnsupported };
  }
}
