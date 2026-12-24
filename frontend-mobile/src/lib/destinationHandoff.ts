import { usableCoords, type Coords } from "./geo";

/** The search screen sends its result to the map screen through route params. */
export type HandoffParams = {
  destLat?: string;
  destLng?: string;
  destLabel?: string;
  destNonce?: string;
  pickNonce?: string;
};

export type Handoff =
  | { kind: "destination"; key: string; place: Coords; label: string }
  | { kind: "pick"; key: string };

export function destinationParams(
  place: { name: string; lat: number; lng: number },
  nonce: number = Date.now(),
): Record<string, string> {
  return {
    destLat: String(place.lat),
    destLng: String(place.lng),
    destLabel: place.name,
    destNonce: String(nonce),
  };
}

export function pickOnMapParams(nonce: number = Date.now()): Record<string, string> {
  return { pickNonce: String(nonce) };
}

/** Each request carries a nonce, so asking for the same thing twice still counts as new. */
export function readHandoff(params: HandoffParams): Handoff | null {
  if (params.pickNonce) return { kind: "pick", key: `pick:${params.pickNonce}` };
  if (!params.destLat || !params.destLng) return null;
  const place = usableCoords(Number(params.destLat), Number(params.destLng));
  if (!place) return null;
  const label = params.destLabel ?? "";
  return { kind: "destination", key: `dest:${place.lat},${place.lng},${label},${params.destNonce ?? ""}`, place, label };
}
