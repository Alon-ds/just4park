import { describe, expect, it, vi } from "vitest";
import type { SavedLot } from "@/api/types";
import { isSavedId, toggleSaved, withSaved, withoutSaved, type SavedLotInput } from "./toggle";

const lot = (id: string): SavedLotInput => ({ lotId: id, name: `Lot ${id}`, lat: 32.07, lng: 34.78, address: null });
const saved = (id: string, at: string): SavedLot => ({ ...lot(id), savedAt: at });

function harness(initial: SavedLot[], deps?: Partial<{ save: () => Promise<unknown>; remove: () => Promise<unknown> }>) {
  let list = initial;
  const writes: SavedLot[][] = [];
  return {
    deps: { save: vi.fn(deps?.save ?? (async () => ({}))), remove: vi.fn(deps?.remove ?? (async () => undefined)) },
    state: { get: () => list, set: (next: SavedLot[]) => { list = next; writes.push(next); }, inFlight: new Set<string>() },
    current: () => list,
    writes,
  };
}

describe("list helpers", () => {
  it("puts a new save first and never duplicates a lot", () => {
    const list = withSaved([saved("a", "2026-12-01T00:00:00Z")], lot("b"), new Date("2026-12-02T00:00:00Z"));
    expect(list.map((l) => l.lotId)).toEqual(["b", "a"]);
    expect(withSaved(list, lot("a")).map((l) => l.lotId)).toEqual(["a", "b"]);
    expect(withoutSaved(list, "b").map((l) => l.lotId)).toEqual(["a"]);
    expect(isSavedId(list, "a")).toBe(true);
    expect(isSavedId(list, "z")).toBe(false);
  });
});

describe("toggleSaved", () => {
  it("saves a lot immediately and keeps it when the server accepts", async () => {
    const h = harness([]);
    const pending = toggleSaved(h.deps, h.state, lot("a"));
    expect(h.current().map((l) => l.lotId)).toEqual(["a"]); // changed before the server answered
    expect(await pending).toBe("saved");
    expect(h.deps.save).toHaveBeenCalledWith("a");
    expect(h.current().map((l) => l.lotId)).toEqual(["a"]);
  });

  it("removes a saved lot", async () => {
    const h = harness([saved("a", "2026-12-01T00:00:00Z")]);
    expect(await toggleSaved(h.deps, h.state, lot("a"))).toBe("removed");
    expect(h.deps.remove).toHaveBeenCalledWith("a");
    expect(h.current()).toEqual([]);
  });

  it("puts the list back when saving fails", async () => {
    const h = harness([], { save: async () => { throw { status: 500, message: "x" }; } });
    expect(await toggleSaved(h.deps, h.state, lot("a"))).toBe("failed");
    expect(h.current()).toEqual([]);
  });

  it("puts the list back when removing fails", async () => {
    const start = [saved("a", "2026-12-01T00:00:00Z")];
    const h = harness(start, { remove: async () => { throw new TypeError("offline"); } });
    expect(await toggleSaved(h.deps, h.state, lot("a"))).toBe("failed");
    expect(h.current()).toBe(start);
  });

  it("reports the server's limit separately", async () => {
    const h = harness([], { save: async () => { throw { status: 409, code: "SAVED_LOT_LIMIT", message: "x" }; } });
    expect(await toggleSaved(h.deps, h.state, lot("a"))).toBe("limit");
    expect(h.current()).toEqual([]);
  });

  it("ignores a second tap on the same lot while the first is still running", async () => {
    let release: () => void = () => undefined;
    const h = harness([], { save: () => new Promise((resolve) => { release = () => resolve({}); }) });
    const first = toggleSaved(h.deps, h.state, lot("a"));
    expect(await toggleSaved(h.deps, h.state, lot("a"))).toBe("busy");
    release();
    expect(await first).toBe("saved");
    expect(h.deps.save).toHaveBeenCalledTimes(1);
    expect(h.state.inFlight.size).toBe(0);
  });

  it("lets different lots change at the same time", async () => {
    const h = harness([]);
    const results = await Promise.all([toggleSaved(h.deps, h.state, lot("a")), toggleSaved(h.deps, h.state, lot("b"))]);
    expect(results).toEqual(["saved", "saved"]);
  });
});
