import type { SavedPlace, SavedPlaceSlot } from "@/api/types";
import { usableCoords } from "@/lib/geo";

export const MAX_PLACE_NAME = 120;
export const MAX_PLACE_ADDRESS = 255;

export type PlaceInput = {
  slot: SavedPlaceSlot | null;
  name: string;
  address: string;
  lat: number;
  lng: number;
};

export type PlaceProblem = "name" | "coords";

/** The same limits the server enforces, checked first so the driver gets a clear message. */
export function validatePlace(input: PlaceInput): PlaceProblem | null {
  const name = input.name.trim();
  if (name.length < 1 || name.length > MAX_PLACE_NAME) return "name";
  if (!usableCoords(input.lat, input.lng)) return "coords";
  return null;
}

export function placeBody(input: PlaceInput) {
  return {
    slot: input.slot,
    name: input.name.trim(),
    address: input.address.trim().slice(0, MAX_PLACE_ADDRESS),
    lat: input.lat,
    lon: input.lng,
  };
}

/** The server allows one home and one work; everything else is an extra place. */
export function splitPlaces(places: SavedPlace[]): { home: SavedPlace | null; work: SavedPlace | null; others: SavedPlace[] } {
  return {
    home: places.find((place) => place.slot === "home") ?? null,
    work: places.find((place) => place.slot === "work") ?? null,
    others: places.filter((place) => place.slot === null),
  };
}

/** What to show as the address of a place picked by position, where no street address is known. */
export function coordinateAddress(lat: number, lng: number): string {
  return `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
}

export type AddressParts = {
  street?: string | null;
  streetNumber?: string | null;
  name?: string | null;
  city?: string | null;
  district?: string | null;
};

/**
 * A short street address ("Dizengoff 10, Tel Aviv") from what a reverse geocoder returned, or null when
 * there is no street. A bare place name is not enough, because it is often just the number of a plot.
 */
export function formatStreetAddress(parts: AddressParts | null | undefined): string | null {
  const street = parts?.street?.trim();
  if (!street) return null;
  const number = parts?.streetNumber?.trim() || (parts?.name && /^\d+[A-Za-z\u05d0-\u05ea]?$/.test(parts.name.trim()) ? parts.name.trim() : "");
  const city = (parts?.city || parts?.district || "").trim();
  const line = number ? `${street} ${number}` : street;
  return (city ? `${line}, ${city}` : line).slice(0, MAX_PLACE_ADDRESS);
}
