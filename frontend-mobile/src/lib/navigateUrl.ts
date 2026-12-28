/** A Google Maps directions link for a parking lot; the native app opens it when installed. */
export function navigateUrl(lat: number, lon: number): string {
  return `https://www.google.com/maps/dir/?api=1&destination=${lat},${lon}`;
}
