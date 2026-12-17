/** Voice search is off unless the build turns it on. Expo inlines this literal at build time. */
export const VOICE_ENABLED = process.env.EXPO_PUBLIC_VOICE_ENABLED === "true";
