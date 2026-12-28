/**
 * Dynamic Expo config. app.json stays the single source of truth for everything static;
 * this file only adds `extra` per build profile (APP_ENV = development | preview | production).
 */
import type { ExpoConfig } from "expo/config";

const DEV_API_BASE_URL = "http://10.100.102.14:8081";
const DEV_LOGIN_EMAIL = "driver01@just4park.test";

export function buildExtra(env: Record<string, string | undefined>): Record<string, string> {
  const releaseBuild = env.NODE_ENV === "production" || !!env.EAS_BUILD;
  if (!env.APP_ENV && releaseBuild) {
    throw new Error("APP_ENV is required for a release build (development | preview | production); refusing to embed the development URL");
  }
  const profile = env.APP_ENV || "development";
  if (profile === "development") {
    return { apiBaseUrl: env.API_BASE_URL || DEV_API_BASE_URL, devLoginEmail: DEV_LOGIN_EMAIL };
  }
  const url = env.API_BASE_URL;
  if (!url) throw new Error(`API_BASE_URL is required for APP_ENV=${profile} (an https URL)`);
  if (!url.startsWith("https://")) throw new Error(`API_BASE_URL must be https:// for APP_ENV=${profile}, got ${url}`);
  return { apiBaseUrl: url };
}

/**
 * Google's iOS sign-in returns to a URL scheme made from the iOS client ID, and an iOS app can only receive
 * schemes registered at build time, so the scheme is added from build env.
 */
export function withGoogleScheme(scheme: ExpoConfig["scheme"], iosClientId: string | undefined): ExpoConfig["scheme"] {
  const suffix = ".apps.googleusercontent.com";
  const id = (iosClientId || "").trim();
  if (!id.endsWith(suffix) || id.length === suffix.length) return scheme;
  const googleScheme = `com.googleusercontent.apps.${id.slice(0, -suffix.length)}`;
  const schemes = ([] as string[]).concat(scheme || []);
  if (!schemes.includes(googleScheme)) schemes.push(googleScheme);
  return schemes.length === 1 ? schemes[0] : schemes;
}

export default ({ config }: { config: ExpoConfig }): ExpoConfig => ({
  ...config,
  scheme: withGoogleScheme(config.scheme, process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID),
  extra: { ...config.extra, ...buildExtra(process.env) },
});
