/**
 * Resolves the API base URL. Release builds must use https: the app sends the login token and voice
 * recordings, and iOS/Android block cleartext traffic in release builds anyway.
 */
export function resolveBaseUrl(configured: string | undefined, isDev: boolean): string {
  const url = (configured ?? "").trim().replace(/\/+$/, "");
  if (!url) throw new Error("API base URL is not configured");
  if (!isDev && !url.startsWith("https://")) {
    throw new Error("Release builds need an https API base URL (set EXPO_PUBLIC_API_BASE_URL)");
  }
  return url;
}
