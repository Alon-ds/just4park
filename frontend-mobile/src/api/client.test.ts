import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const secure = vi.hoisted(() => ({ token: "token-1" as string | null }));
vi.mock("expo-constants", () => ({ default: { expoConfig: { extra: { apiBaseUrl: "http://dev.test:5173" } } } }));
vi.mock("expo-secure-store", () => ({
  getItemAsync: async () => secure.token,
  setItemAsync: async (_k: string, v: string) => { secure.token = v; },
  deleteItemAsync: async () => { secure.token = null; },
}));

import searchV2 from "./__fixtures__/search-v2.json";
import { api, appeals, auth, bookings, lots, savedLots, savedPlaces, setUnauthorizedHandler, voice } from "./client";
import placesFixture from "./__fixtures__/saved-places.json";
import bookingsFixture from "./__fixtures__/bookings-mine.json";
import appealsFixture from "./__fixtures__/appeals-list.json";

const calls: Array<{ url: string; init: RequestInit }> = [];
let respond: (url: string) => Response;

beforeEach(() => {
  calls.length = 0;
  secure.token = "token-1";
  respond = () => new Response("{}", { headers: { "content-type": "application/json" } });
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    return respond(url);
  });
});
afterEach(() => {
  vi.unstubAllGlobals();
  setUnauthorizedHandler(null);
});

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

describe("real backend endpoints", () => {
  it("searches the V2 endpoint with the V2 body and adapts the response", async () => {
    respond = () => json(searchV2);
    const { results } = await lots.search({ destination: { lat: 32.07, lng: 34.78 }, durationMinutes: 120 });

    expect(calls[0].url).toBe("http://dev.test:5173/api/lots/v1/lots/search/v2");
    expect(calls[0].init.method).toBe("POST");
    expect(JSON.parse(String(calls[0].init.body))).toMatchObject({ destination: { lat: 32.07, lon: 34.78 } });
    expect(results).toHaveLength(3);
    expect(results[0].price?.total).toBe(30);
  });

  it("sends the bearer token and JSON content type", async () => {
    await api.get("/api/users/auth/me");
    expect(calls[0].init.headers).toMatchObject({ Authorization: "Bearer token-1" });
    await api.post("/x", { a: 1 });
    expect(calls[1].init.headers).toMatchObject({ "Content-Type": "application/json" });
  });

  it("logs in through dev-login and loads the profile from /auth/me", async () => {
    respond = () => json({ access_token: "abc", token_type: "bearer" });
    expect((await auth.devLogin("driver01@just4park.test")).access_token).toBe("abc");
    expect(calls[0].url).toBe("http://dev.test:5173/api/users/auth/dev-login");
    expect(JSON.parse(String(calls[0].init.body))).toEqual({ email: "driver01@just4park.test", roles: ["driver"] });
    await auth.me();
    expect(calls[1].url).toBe("http://dev.test:5173/api/users/auth/me");
  });

  it("exchanges a Google ID token and nonce at the backend endpoint", async () => {
    respond = () => json({ access_token: "app-token", token_type: "bearer" });
    expect((await auth.googleIdToken("the-id-token", "the-nonce")).access_token).toBe("app-token");
    expect(calls[0].url).toBe("http://dev.test:5173/api/users/auth/google/id-token");
    expect(JSON.parse(String(calls[0].init.body))).toEqual({ id_token: "the-id-token", nonce: "the-nonce" });
  });

  it("loads the driver's bookings from the marketplace service", async () => {
    respond = () => json(bookingsFixture);
    const list = await bookings.mine();
    expect(calls[0].url).toBe("http://dev.test:5173/api/marketplace/v1/bookings/mine");
    expect(calls[0].init.method).toBe("GET");
    expect(list).toHaveLength(3);
  });

  it("lists appeals and uploads a ticket photo to the appeals service path", async () => {
    respond = () => json(appealsFixture);
    expect(await appeals.list()).toHaveLength(3);
    expect(calls[0].url).toBe("http://dev.test:5173/api/appeals/v1/appeals");

    respond = () => json({ id: "a1", status: "uploaded" }, 201);
    await appeals.upload({ uri: "file:///ticket.jpg", name: "ticket.jpg", type: "image/jpeg" });
    expect(calls[1].url).toBe("http://dev.test:5173/api/appeals/v1/appeals");
    expect(calls[1].init.method).toBe("POST");
    expect(calls[1].init.body).toBeInstanceOf(FormData);
    expect((calls[1].init.headers as Record<string, string>)["Content-Type"]).toBeUndefined();
  });

  it("lists, saves and removes saved lots at the user service", async () => {
    respond = () => json([]);
    expect(await savedLots.list()).toEqual([]);
    expect(calls[0].url).toBe("http://dev.test:5173/api/users/v1/saved-lots");
    await savedLots.save("lot/with space");
    expect(calls[1].url).toBe("http://dev.test:5173/api/users/v1/saved-lots/lot%2Fwith%20space");
    expect(calls[1].init.method).toBe("PUT");
    respond = () => new Response(null, { status: 204 });
    await savedLots.remove("lot-1");
    expect(calls[2].url).toBe("http://dev.test:5173/api/users/v1/saved-lots/lot-1");
    expect(calls[2].init.method).toBe("DELETE");
  });

  it("lists, creates and removes saved places at the saved-locations path", async () => {
    respond = () => json(placesFixture);
    expect(await savedPlaces.list()).toHaveLength(3);
    expect(calls[0].url).toBe("http://dev.test:5173/api/users/v1/saved-locations");

    respond = () => json(placesFixture[0], 201);
    const saved = await savedPlaces.create({ slot: "home", name: " My home ", address: "", lat: 32.08, lng: 34.78 });
    expect(saved).toMatchObject({ slot: "home", name: "My home", lng: 34.78 });
    expect(calls[1].init.method).toBe("POST");
    expect(JSON.parse(String(calls[1].init.body))).toEqual({ slot: "home", name: "My home", address: "", lat: 32.08, lon: 34.78 });

    respond = () => new Response(null, { status: 204 });
    await savedPlaces.remove("id/1");
    expect(calls[2].url).toBe("http://dev.test:5173/api/users/v1/saved-locations/id%2F1");
    expect(calls[2].init.method).toBe("DELETE");
  });

  it("uploads voice as multipart without forcing a JSON content type", async () => {
    respond = () => json({ transcript: "x", language: "he-IL", duration_ms: 1000 });
    await voice.transcribe({ uri: "file:///a.m4a", mimeType: "audio/mp4", durationMs: 1234.4 });
    expect(calls[0].url).toBe("http://dev.test:5173/api/assistant/v1/voice/transcribe");
    expect(calls[0].init.body).toBeInstanceOf(FormData);
    expect((calls[0].init.headers as Record<string, string>)["Content-Type"]).toBeUndefined();
    expect((calls[0].init.body as FormData).get("duration_ms")).toBe("1234");
  });
});

describe("errors", () => {
  it("reads the backend error code and message", async () => {
    respond = () => json({ error: { code: "VOICE_NO_SPEECH", message: "No speech was detected" } }, 422);
    await expect(api.get("/x")).rejects.toMatchObject({ status: 422, code: "VOICE_NO_SPEECH", message: "No speech was detected" });
  });

  it("signs the user out when the stored token is rejected", async () => {
    const onUnauthorized = vi.fn();
    setUnauthorizedHandler(onUnauthorized);
    respond = () => json({ error: { code: "TOKEN_EXPIRED", message: "x" } }, 401);
    await expect(api.get("/x")).rejects.toMatchObject({ status: 401 });
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it("does not sign out on a 401 when no token was sent (a failed login attempt)", async () => {
    secure.token = null;
    const onUnauthorized = vi.fn();
    setUnauthorizedHandler(onUnauthorized);
    respond = () => json({ error: { code: "UNAUTHENTICATED", message: "x" } }, 401);
    await expect(api.get("/x")).rejects.toMatchObject({ status: 401 });
    expect(onUnauthorized).not.toHaveBeenCalled();
  });
});
