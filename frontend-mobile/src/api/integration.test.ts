import { beforeAll, describe, expect, it, vi } from "vitest";

const secure = vi.hoisted(() => ({ token: null as string | null }));
vi.mock("expo-constants", () => ({ default: { expoConfig: { extra: {} } } }));
vi.mock("expo-secure-store", () => ({
  getItemAsync: async () => secure.token,
  setItemAsync: async (_k: string, v: string) => { secure.token = v; },
  deleteItemAsync: async () => { secure.token = null; },
}));

import { splitBookings } from "./adapters";
import { api, appeals, auth, bookings, lots, savedLots, savedPlaces, setToken } from "./client";
import { splitPlaces } from "@/places/savedPlaces";

// Runs the real client against a running backend (dev server or nginx in front of the services):
//   MOBILE_E2E_BASE_URL=http://127.0.0.1:5199 npm test
// The backend needs ENV=dev (for dev-login), the lots below (e2e-0 "Sarona lot" near 32.0719,34.7872),
// and for driver01@just4park.test three bookings with payments: confirmed, completed and cancelled.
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

  it("loads the driver's real bookings and splits them into active and past", async () => {
    const list = await bookings.mine();
    expect(list.map((b) => b.status).sort()).toEqual(["cancelled", "completed", "confirmed"]);
    expect(list.every((b) => b.total === 45)).toBe(true);
    const { active, past } = splitBookings(list);
    expect(active.map((b) => b.status)).toEqual(["confirmed"]);
    expect(past.map((b) => b.status)).toEqual(["cancelled", "completed"]);
    expect(active[0].paymentStatus).toBe("paid");
  });

  describe("saved places", () => {
    const at = (lat: number, lng: number) => ({ lat, lng });

    it("sets home, replaces it in place, adds an extra place and deletes", async () => {
      for (const place of await savedPlaces.list()) await savedPlaces.remove(place.id);

      const home = await savedPlaces.create({ slot: "home", name: "My home", address: "A 1", ...at(32.07, 34.78) });
      const replaced = await savedPlaces.create({ slot: "home", name: "New home", address: "B 2", ...at(32.08, 34.79) });
      expect(replaced.id).toBe(home.id); // the server updates the occupied slot instead of adding a second home

      const gym = await savedPlaces.create({ slot: null, name: "Gym", address: "", ...at(32.1, 34.8) });
      const parts = splitPlaces(await savedPlaces.list());
      expect(parts.home).toMatchObject({ id: home.id, name: "New home", address: "B 2", lat: 32.08, lng: 34.79 });
      expect(parts.work).toBeNull();
      expect(parts.others.map((p) => p.id)).toEqual([gym.id]);

      const edited = await savedPlaces.update(gym.id, { slot: null, name: "Gym 2", address: "C 3", ...at(32.11, 34.81) });
      expect(edited).toMatchObject({ id: gym.id, slot: null, name: "Gym 2", address: "C 3", lat: 32.11, lng: 34.81 });
      expect(splitPlaces(await savedPlaces.list()).others).toHaveLength(1);
      await expect(savedPlaces.update(gym.id, { slot: null, name: "  ", address: "", ...at(32.1, 34.8) })).rejects.toMatchObject({ status: 422 });

      await savedPlaces.remove(gym.id);
      await expect(savedPlaces.remove(gym.id)).rejects.toMatchObject({ status: 404 });
      await savedPlaces.remove(home.id);
      expect(await savedPlaces.list()).toEqual([]);
    });

    it("lets the server refuse an unknown slot and an impossible position", async () => {
      const body = { slot: null, name: "X", address: "", lat: 32.07, lon: 34.78 };
      await expect(api.post("/api/users/v1/saved-locations", { ...body, slot: "school" })).rejects.toMatchObject({ status: 422 });
      await expect(api.post("/api/users/v1/saved-locations", { ...body, lat: 95 })).rejects.toMatchObject({ status: 422 });
      await expect(api.post("/api/users/v1/saved-locations", { ...body, name: "   " })).rejects.toMatchObject({ status: 422 });
      expect(await savedPlaces.list()).toEqual([]);
    });
  });

  describe("saved lots", () => {
    it("saves, lists, repeats and removes a lot", async () => {
      await savedLots.remove("e2e-0");
      expect(await savedLots.list()).toEqual([]);

      await savedLots.save("e2e-0");
      await savedLots.save("e2e-0"); // saving again is not an error
      const list = await savedLots.list();
      expect(list).toHaveLength(1);
      expect(list[0]).toMatchObject({ lotId: "e2e-0", name: "Sarona lot", lat: 32.0725, lng: 34.7868, address: "Street 0" });

      await savedLots.save("e2e-1");
      expect((await savedLots.list()).map((l) => l.lotId)).toEqual(["e2e-1", "e2e-0"]); // newest first

      await savedLots.remove("e2e-0");
      await savedLots.remove("e2e-0"); // removing again is not an error
      expect((await savedLots.list()).map((l) => l.lotId)).toEqual(["e2e-1"]);
      await savedLots.remove("e2e-1");
    });

    it("refuses to save a lot that does not exist", async () => {
      await expect(savedLots.save("does-not-exist")).rejects.toMatchObject({ status: 404, code: "NOT_FOUND" });
    });
  });

  describe("appeals", () => {
    // A minimal valid JPEG with a random comment segment, so each run is a new file.
    function ticketPhoto(): File {
      const base = Uint8Array.from(
        atob("/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA="),
        (c) => c.charCodeAt(0),
      );
      const comment = new TextEncoder().encode(`run-${Date.now()}-${Math.random()}`);
      const segment = Uint8Array.from([0xff, 0xfe, (comment.length + 2) >> 8, (comment.length + 2) & 0xff, ...comment]);
      return new File([base.slice(0, 2), segment, base.slice(2)], "ticket.jpg", { type: "image/jpeg" });
    }
    function form(file: File): FormData {
      const f = new FormData();
      f.append("file", file);
      return f;
    }

    it("starts empty, stores an uploaded ticket and lists it", async () => {
      const before = await appeals.list();
      const created = await api.postForm<{ id: string; status: string }>("/api/appeals/v1/appeals", form(ticketPhoto()));
      expect(created.id).toBeTruthy();
      const after = await appeals.list();
      expect(after).toHaveLength(before.length + 1);
      const mine = after.find((a) => a.id === created.id);
      expect(mine).toMatchObject({ status: created.status, ticketNumber: null, submissionReference: null });
      expect(after[0].id).toBe(created.id); // newest first
    });

    it("rejects the same photo twice with the duplicate code", async () => {
      const photo = ticketPhoto();
      await api.postForm("/api/appeals/v1/appeals", form(photo));
      await expect(api.postForm("/api/appeals/v1/appeals", form(photo))).rejects.toMatchObject({
        status: 409,
        code: "DUPLICATE_APPEAL",
      });
    });

    it("rejects a file that is not an image", async () => {
      const text = new File(["not a ticket"], "note.txt", { type: "text/plain" });
      await expect(api.postForm("/api/appeals/v1/appeals", form(text))).rejects.toMatchObject({ status: 415 });
    });
  });
});
