import "@testing-library/jest-dom/vitest";

Object.defineProperty(window, "isSecureContext", { value: true, writable: true });

// Node >= 22 exposes an experimental global `localStorage` (without methods unless
// --localstorage-file is set) that shadows jsdom's. Restore a working Storage in tests.
for (const name of ["localStorage", "sessionStorage"] as const) {
  const current = (globalThis as Record<string, unknown>)[name] as Storage | undefined;
  if (!current || typeof current.getItem !== "function") {
    const data = new Map<string, string>();
    const storage: Storage = {
      get length() { return data.size; },
      clear: () => data.clear(),
      getItem: (k) => (data.has(k) ? data.get(k)! : null),
      key: (i) => Array.from(data.keys())[i] ?? null,
      removeItem: (k) => { data.delete(k); },
      setItem: (k, v) => { data.set(k, String(v)); },
    };
    Object.defineProperty(globalThis, name, { value: storage, configurable: true, writable: true });
    Object.defineProperty(window, name, { value: storage, configurable: true, writable: true });
  }
}
