import { describe, expect, it, vi } from "vitest";
import { restoreSession, signIn, signInWithGoogle, type SessionDeps } from "./session";

const user = { id: "u1", email: "driver01@just4park.test", roles: ["driver"] };

function deps(overrides: Partial<SessionDeps> = {}): SessionDeps & { stored: { token: string | null } } {
  const stored = { token: null as string | null };
  return {
    stored,
    getToken: async () => stored.token,
    setToken: async (value) => { stored.token = value; },
    devLogin: async () => ({ access_token: "new-token" }),
    googleLogin: async () => ({ access_token: "google-token" }),
    me: async () => user,
    ...overrides,
  };
}

describe("signIn", () => {
  it("stores the token and returns the profile, sending a trimmed lowercase email", async () => {
    const devLogin = vi.fn(async () => ({ access_token: "new-token" }));
    const d = deps({ devLogin });
    await expect(signIn(d, "  Driver01@Just4Park.test ")).resolves.toEqual(user);
    expect(devLogin).toHaveBeenCalledWith("driver01@just4park.test");
    expect(d.stored.token).toBe("new-token");
  });

  it("drops the token when the profile cannot be loaded with it", async () => {
    const d = deps({ me: async () => { throw { status: 500, message: "x" }; } });
    await expect(signIn(d, "a@b.test")).rejects.toMatchObject({ status: 500 });
    expect(d.stored.token).toBeNull();
  });

  it("surfaces a rejected login without storing anything", async () => {
    const d = deps({ devLogin: async () => { throw { status: 404, message: "Not Found" }; } });
    await expect(signIn(d, "a@b.test")).rejects.toMatchObject({ status: 404 });
    expect(d.stored.token).toBeNull();
  });
});

describe("signInWithGoogle", () => {
  it("sends the ID token and nonce, stores the app token and returns the profile", async () => {
    const googleLogin = vi.fn(async () => ({ access_token: "google-token" }));
    const d = deps({ googleLogin });
    await expect(signInWithGoogle(d, "id-token-value", "nonce-value")).resolves.toEqual(user);
    expect(googleLogin).toHaveBeenCalledWith("id-token-value", "nonce-value");
    expect(d.stored.token).toBe("google-token");
  });

  it("stores nothing when Google sign-in is rejected", async () => {
    const d = deps({ googleLogin: async () => { throw { status: 401, code: "GOOGLE_TOKEN_INVALID", message: "x" }; } });
    await expect(signInWithGoogle(d, "t", "n")).rejects.toMatchObject({ status: 401, code: "GOOGLE_TOKEN_INVALID" });
    expect(d.stored.token).toBeNull();
  });

  it("drops the token when the profile cannot be loaded with it", async () => {
    const d = deps({ me: async () => { throw { status: 500, message: "x" }; } });
    await expect(signInWithGoogle(d, "t", "n")).rejects.toMatchObject({ status: 500 });
    expect(d.stored.token).toBeNull();
  });
});

describe("restoreSession", () => {
  it("is signed out without a saved token and does not call the server", async () => {
    const me = vi.fn(async () => user);
    expect(await restoreSession(deps({ me }))).toEqual({ kind: "signed_out" });
    expect(me).not.toHaveBeenCalled();
  });

  it("restores a valid session", async () => {
    const d = deps();
    d.stored.token = "saved";
    expect(await restoreSession(d)).toEqual({ kind: "signed_in", user });
  });

  it("removes an expired token", async () => {
    const d = deps({ me: async () => { throw { status: 401, message: "x" }; } });
    d.stored.token = "old";
    expect(await restoreSession(d)).toEqual({ kind: "signed_out" });
    expect(d.stored.token).toBeNull();
  });

  it("keeps the token when the server cannot be reached", async () => {
    const d = deps({ me: async () => { throw new TypeError("Network request failed"); } });
    d.stored.token = "saved";
    expect(await restoreSession(d)).toEqual({ kind: "offline" });
    expect(d.stored.token).toBe("saved");
  });
});
