import { describe, expect, it } from "vitest";
import { resolveBaseUrl } from "./baseUrl";

describe("resolveBaseUrl", () => {
  it("allows plain http only in development", () => {
    expect(resolveBaseUrl("http://10.0.0.5:5443", true)).toBe("http://10.0.0.5:5443");
    expect(() => resolveBaseUrl("http://10.0.0.5:5443", false)).toThrow(/https/);
  });

  it("accepts https in release builds and trims trailing slashes and spaces", () => {
    expect(resolveBaseUrl(" https://api.example.test// ", false)).toBe("https://api.example.test");
  });

  it("rejects a missing address in every build", () => {
    expect(() => resolveBaseUrl(undefined, true)).toThrow(/not configured/);
    expect(() => resolveBaseUrl("  ", false)).toThrow(/not configured/);
  });

  it("does not treat a lookalike scheme as https", () => {
    expect(() => resolveBaseUrl("http://https://evil.test", false)).toThrow();
    expect(() => resolveBaseUrl("ftp://api.example.test", false)).toThrow();
  });
});
