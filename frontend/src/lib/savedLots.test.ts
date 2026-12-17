import { AxiosError } from "axios";
import { describe, expect, it, vi } from "vitest";
import { toggleSavedId, type SavedState } from "./savedLots";

function harness(initial: string[] = [], deps?: { save?: () => Promise<unknown>; remove?: () => Promise<unknown> }) {
  let ids: ReadonlySet<string> = new Set(initial);
  const state: SavedState = { get: () => ids, set: (next) => { ids = next; }, inFlight: new Set() };
  return {
    state,
    current: () => [...ids],
    deps: { save: vi.fn(deps?.save ?? (async () => ({}))), remove: vi.fn(deps?.remove ?? (async () => undefined)) },
  };
}

const apiError = (status: number, code: string) =>
  new AxiosError("x", "ERR_BAD_REQUEST", undefined, undefined, {
    status,
    data: { error: { code, message: "x" } },
  } as never);

describe("toggleSavedId", () => {
  it("adds the lot immediately and keeps it when the server accepts", async () => {
    const h = harness();
    const pending = toggleSavedId(h.deps, h.state, "a");
    expect(h.current()).toEqual(["a"]);
    expect(await pending).toBe("saved");
    expect(h.deps.save).toHaveBeenCalledWith("a");
  });

  it("removes a saved lot", async () => {
    const h = harness(["a", "b"]);
    expect(await toggleSavedId(h.deps, h.state, "a")).toBe("removed");
    expect(h.deps.remove).toHaveBeenCalledWith("a");
    expect(h.current()).toEqual(["b"]);
  });

  it("restores the set when the server refuses", async () => {
    const failing = harness([], { save: async () => { throw apiError(500, "INTERNAL"); } });
    expect(await toggleSavedId(failing.deps, failing.state, "a")).toBe("failed");
    expect(failing.current()).toEqual([]);

    const keeps = harness(["a"], { remove: async () => { throw new Error("offline"); } });
    expect(await toggleSavedId(keeps.deps, keeps.state, "a")).toBe("failed");
    expect(keeps.current()).toEqual(["a"]);
  });

  it("reports the server's limit separately", async () => {
    const h = harness([], { save: async () => { throw apiError(409, "SAVED_LOT_LIMIT"); } });
    expect(await toggleSavedId(h.deps, h.state, "a")).toBe("limit");
    expect(h.current()).toEqual([]);
  });

  it("ignores a second tap on the same lot while the first is running", async () => {
    let release: () => void = () => undefined;
    const h = harness([], { save: () => new Promise((resolve) => { release = () => resolve({}); }) });
    const first = toggleSavedId(h.deps, h.state, "a");
    expect(await toggleSavedId(h.deps, h.state, "a")).toBe("busy");
    release();
    expect(await first).toBe("saved");
    expect(h.deps.save).toHaveBeenCalledTimes(1);
    expect(h.state.inFlight.size).toBe(0);
  });

  it("lets different lots change at the same time", async () => {
    const h = harness();
    expect(await Promise.all([toggleSavedId(h.deps, h.state, "a"), toggleSavedId(h.deps, h.state, "b")])).toEqual(["saved", "saved"]);
    expect(h.current().sort()).toEqual(["a", "b"]);
  });
});
