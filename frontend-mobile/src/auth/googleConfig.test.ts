import { afterEach, describe, expect, it } from "vitest";
import { withGoogleScheme } from "../../app.config";
import { googleClientIds, googleSignInAvailable, iosRedirectScheme, nonceFromBytes } from "./googleConfig";

describe("googleClientIds", () => {
  it("trims values and treats blanks as missing", () => {
    expect(googleClientIds({ ios: " a.apps.googleusercontent.com ", android: "  ", web: undefined })).toEqual({
      ios: "a.apps.googleusercontent.com",
      android: undefined,
      web: undefined,
    });
  });
});

describe("googleSignInAvailable", () => {
  const ids = { ios: "i", android: undefined, web: "w" };
  it("needs the client ID of the current platform", () => {
    expect(googleSignInAvailable(ids, "ios")).toBe(true);
    expect(googleSignInAvailable(ids, "android")).toBe(false);
    expect(googleSignInAvailable(ids, "web")).toBe(true);
    expect(googleSignInAvailable({}, "ios")).toBe(false);
  });
});

describe("iosRedirectScheme", () => {
  it("reverses the client ID into the scheme Google redirects to", () => {
    expect(iosRedirectScheme("1234-abc.apps.googleusercontent.com")).toBe("com.googleusercontent.apps.1234-abc");
  });
  it("rejects anything that is not a Google client ID", () => {
    expect(iosRedirectScheme("not-a-client-id")).toBeNull();
    expect(iosRedirectScheme(".apps.googleusercontent.com")).toBeNull();
  });
});

describe("nonceFromBytes", () => {
  it("encodes bytes as zero-padded hex", () => {
    expect(nonceFromBytes(new Uint8Array([0, 15, 16, 255]))).toBe("000f10ff");
  });
});

describe("withGoogleScheme (app.config.ts)", () => {
  it("leaves the scheme alone without an iOS client ID", () => {
    expect(withGoogleScheme("just4park", undefined)).toBe("just4park");
  });

  it("adds Google's iOS redirect scheme next to the app scheme", () => {
    expect(withGoogleScheme("just4park", "1234-abc.apps.googleusercontent.com")).toEqual([
      "just4park",
      "com.googleusercontent.apps.1234-abc",
    ]);
  });

  it("ignores a value that is not a client ID", () => {
    expect(withGoogleScheme("just4park", "garbage")).toBe("just4park");
  });
});
