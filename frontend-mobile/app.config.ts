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

export default ({ config }: { config: ExpoConfig }): ExpoConfig => ({
  ...config,
  extra: { ...config.extra, ...buildExtra(process.env) },
});
