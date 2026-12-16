export type GoogleClientIds = { ios?: string; android?: string; web?: string };

const CLIENT_ID_SUFFIX = ".apps.googleusercontent.com";

/**
 * Client IDs come from build-time env. Expo only inlines literal `process.env.EXPO_PUBLIC_*`
 * references, so each one is written out here instead of reading the whole env object.
 */
export function googleClientIds(
  env: GoogleClientIds = {
    ios: process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID,
    android: process.env.EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID,
    web: process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID,
  },
): GoogleClientIds {
  const clean = (value: string | undefined) => (value && value.trim() ? value.trim() : undefined);
  return { ios: clean(env.ios), android: clean(env.android), web: clean(env.web) };
}

/** The sign-in needs the client ID of the platform it runs on. */
export function googleSignInAvailable(ids: GoogleClientIds, platform: string): boolean {
  if (platform === "ios") return !!ids.ios;
  if (platform === "android") return !!ids.android;
  return !!ids.web;
}

/** The redirect scheme Google expects for an iOS client: the client ID with its parts reversed. */
export function iosRedirectScheme(iosClientId: string): string | null {
  if (!iosClientId.endsWith(CLIENT_ID_SUFFIX)) return null;
  const id = iosClientId.slice(0, -CLIENT_ID_SUFFIX.length);
  return id ? `com.googleusercontent.apps.${id}` : null;
}

/** A random value that binds one sign-in request to the ID token that comes back. */
export function nonceFromBytes(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}
