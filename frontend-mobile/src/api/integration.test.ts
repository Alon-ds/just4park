import { beforeAll, describe, expect, it, vi } from "vitest";

const secure = vi.hoisted(() => ({ token: null as string | null }));
vi.mock("expo-constants", () => ({ default: { expoConfig: { extra: {} } } }));
vi.mock("expo-secure-store", () => ({
  getItemAsync: async () => secure.token,
  setItemAsync: async (_k: string, v: string) => { secure.token = v; },
  deleteItemAsync: async () => { secure.token = null; },
}));

import { api, auth, lots, setToken } from "./client";

// Runs the real client against a running backend (dev server or nginx in front of the services):
//   MOBILE_E2E_BASE_URL=http://127.0.0.1:5199 npm test
// The backend needs ENV=dev (for dev-login) and the lots below: e2e-0 "Sarona lot" near 32.0719,34.7872.
const BASE = process.env.MOBILE_E2E_BASE_URL;

describe.skipIf(!BASE)("mobile client against the real backend", () => {
  beforeAll(() => {
    process.env.EXPO_PUBLIC_API_BASE_URL = BASE;
  });

  it("rejects requests without a token", async () => {
    await setToken(null);
    await expect(auth.me()).rejects.toMatchObject({ status: 401 });
  });

  it("signs in with dev-login and loads the profile", async () => {
    const { access_token } = await auth.devLogin("driver01@just4park.test");
    await setToken(access_token);
    expect(await auth.me()).toMatchObject({ email: "driver01@just4park.test", roles: ["driver"] });
  });

  it("finds lots near a destination through the V2 search", async () => {
    const { results } = await lots.search({ destination: { lat: 32.0719, lng: 34.7872 }, durationMinutes: 120 });
    const sarona = results.find((lot) => lot.id === "e2e-0");
    expect(sarona).toMatchObject({ name: "Sarona lot", lat: 32.0725, lng: 34.7868 });
    expect(typeof sarona?.status).toBe("string");
    // The seeded tariff is not verified, so no price may be shown.
    expect(sarona?.price).toBeNull();
  });

  it("loads one lot by id", async () => {
    expect(await lots.byId("e2e-0")).toMatchObject({ id: "e2e-0", name: "Sarona lot", capacity: 100 });
  });

  it("reads the backend error body for a missing lot", async () => {
    await expect(lots.byId("does-not-exist")).rejects.toMatchObject({ status: 404, code: "NOT_FOUND" });
  });

  it("reaches the voice endpoint and reads its error when voice is off", async () => {
    const mp4 = new Uint8Array([0, 0, 0, 0x20, 0x66, 0x74, 0x79, 0x70, 0x69, 0x73, 0x6f, 0x6d, 0, 0, 0, 0]);
    const form = new FormData();
    form.append("audio", new File([mp4], "voice.m4a", { type: "audio/mp4" }));
    form.append("language", "he-IL");
    await expect(api.postForm("/api/assistant/v1/voice/transcribe", form)).rejects.toMatchObject({
      status: 503,
      code: "VOICE_UNAVAILABLE",
    });
  });
});
