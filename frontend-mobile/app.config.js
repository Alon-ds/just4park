// Extends app.json. Google's iOS sign-in returns to a URL scheme made from the iOS client ID, and an
// iOS app can only receive schemes registered at build time, so the scheme is added from build env.
module.exports = ({ config }) => {
  const iosClientId = (process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID || "").trim();
  const suffix = ".apps.googleusercontent.com";
  if (!iosClientId.endsWith(suffix) || iosClientId.length === suffix.length) return config;
  const googleScheme = `com.googleusercontent.apps.${iosClientId.slice(0, -suffix.length)}`;
  const schemes = [].concat(config.scheme || []);
  if (!schemes.includes(googleScheme)) schemes.push(googleScheme);
  return { ...config, scheme: schemes.length === 1 ? schemes[0] : schemes };
};
