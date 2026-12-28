import * as Location from "expo-location";
import { withTimeout } from "./geo";
import { formatStreetAddress } from "@/places/savedPlaces";

const GEOCODE_TIMEOUT_MS = 5_000;

/**
 * The street address of a position, from the phone's own geocoder (it may contact Apple or Google).
 * Returns null on any failure, so callers keep showing the coordinates.
 */
export async function streetAddressAt(lat: number, lng: number): Promise<string | null> {
  try {
    const [found] = await withTimeout(Location.reverseGeocodeAsync({ latitude: lat, longitude: lng }), GEOCODE_TIMEOUT_MS);
    return formatStreetAddress(found);
  } catch {
    return null;
  }
}
