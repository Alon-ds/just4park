import type { Lot } from "./client.ts";
import { he } from "../i18n/he.ts";

/** Subset of public-lots-service SearchResponseV2 that the app reads. */
type RawLeg = { duration_seconds?: number | null; distance_meters?: number | null };
export type RawRecommendation = {
  lot_id: string;
  name: string;
  address: string | null;
  lat: number;
  lon: number;
  distance_m: number;
  walking?: RawLeg;
  driving?: RawLeg;
  price?: { total_agorot: number | null; status: "exact" | "estimated" | "unavailable" };
  availability?: { tier?: string };
  is_demo?: boolean;
};

const KNOWN_STATUS = new Set(["AVAILABLE", "LIMITED", "ALMOST_FULL", "FULL", "UNKNOWN", "CLOSED"]);

export function toLot(r: RawRecommendation, kind: "public" | "private"): Lot {
  const tier = r.availability?.tier ?? "UNKNOWN";
  const minutes = (leg?: RawLeg) => (leg?.duration_seconds != null ? Math.round(leg.duration_seconds / 60) : null);
  return {
    id: r.lot_id,
    name: r.name,
    address: r.address ?? undefined,
    lat: r.lat,
    lng: r.lon,
    status: (KNOWN_STATUS.has(tier) ? tier : "UNKNOWN") as Lot["status"],
    price: r.price?.total_agorot != null
      ? { total: r.price.total_agorot / 100, currency: "ILS", isEstimated: r.price.status !== "exact" }
      : null,
    driveMinutes: minutes(r.driving),
    walkMinutes: minutes(r.walking),
    walkDistanceM: r.walking?.distance_meters ?? r.distance_m,
    isPrivate: kind === "private",
    isDemo: r.is_demo === true,
  };
}

/** How far the shown price can be trusted. The price of a demo lot is invented, not an estimate. */
export function priceHint(lot: Lot): string {
  if (lot.isDemo) return he.lot.demoPrice;
  return lot.price?.isEstimated ? he.lot.estimated : he.lot.verified;
}
