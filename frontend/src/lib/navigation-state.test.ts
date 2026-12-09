import { describe, expect, it } from "vitest";
import {
  abortInflight,
  classifyNavigationError,
  etaRequestKey,
  getInflight,
  getNavigationDiagnostic,
  removeInflight,
  setInflight,
} from "./navigation-state";

describe("etaRequestKey", () => {
  it("produces a stable key from origin, destination and departure", () => {
    const key = etaRequestKey({ lat: 32.08, lon: 34.78 }, { lat: 32.07, lon: 34.77 }, "2030-01-01T08:00");
    expect(key).toBe("32.08,34.78|32.07,34.77|2030-01-01T08:00");
  });

  it("produces different keys for different inputs", () => {
    const a = etaRequestKey({ lat: 32.08, lon: 34.78 }, { lat: 32.07, lon: 34.77 }, "2030-01-01T08:00");
    const b = etaRequestKey({ lat: 32.08, lon: 34.78 }, { lat: 32.07, lon: 34.77 }, "2030-01-01T09:00");
    expect(a).not.toBe(b);
  });
});

describe("classifyNavigationError", () => {
  function mockAxiosError(code: string, status: number) {
    return { response: { status, data: { error: { code, message: "test" } } } };
  }

  it("classifies budget exhaustion", () => {
    expect(classifyNavigationError(mockAxiosError("ROUTES_BUDGET_EXHAUSTED", 503))).toBe("budget_exhausted");
  });

  it("classifies rate limiting", () => {
    expect(classifyNavigationError(mockAxiosError("ROUTES_RATE_LIMITED", 429))).toBe("rate_limited");
  });

  it("classifies disabled routes", () => {
    expect(classifyNavigationError(mockAxiosError("ROUTES_DISABLED", 503))).toBe("provider_unavailable");
  });

  it("classifies timeout", () => {
    expect(classifyNavigationError(mockAxiosError("ROUTES_TIMEOUT", 504))).toBe("provider_timeout");
  });

  it("classifies 401 as authentication failure", () => {
    expect(classifyNavigationError({ response: { status: 401, data: {} } })).toBe("authentication_failure");
  });

  it("classifies 422 as invalid input", () => {
    expect(classifyNavigationError({ response: { status: 422, data: {} } })).toBe("invalid_input");
  });

  it("falls back to provider_unavailable for unknown errors", () => {
    expect(classifyNavigationError(new Error("network"))).toBe("provider_unavailable");
  });

  it("uses sanitized AWS diagnostics to classify route auth and validation failures", () => {
    expect(classifyNavigationError({
      response: { status: 502, data: { error: { code: "ROUTES_UNAVAILABLE", details: { diagnostic_code: "AWS_CREDENTIALS_EXPIRED" } } } },
    })).toBe("authentication_failure");
    expect(classifyNavigationError({
      response: { status: 502, data: { error: { code: "ROUTES_UNAVAILABLE", details: { diagnostic_code: "AWS_INVALID_REQUEST" } } } },
    })).toBe("invalid_input");
    expect(classifyNavigationError({
      response: { status: 504, data: { error: { code: "ROUTES_UNAVAILABLE", details: { diagnostic_code: "AWS_PROVIDER_TIMEOUT" } } } },
    })).toBe("provider_timeout");
  });

  it("exposes only sanitized development diagnostics", () => {
    expect(getNavigationDiagnostic({
      response: {
        data: {
          error: {
            details: {
              diagnostic_code: "AWS_CREDENTIALS_EXPIRED",
              correlation_id: "0123456789abcdef0123456789abcdef",
            },
          },
        },
      },
    })).toBe("AWS_CREDENTIALS_EXPIRED · 0123456789abcdef0123456789abcdef");
    expect(getNavigationDiagnostic({
      response: { data: { error: { details: { diagnostic_code: "secret value", correlation_id: "bad" } } } },
    })).toBeNull();
  });
});

describe("inflight management", () => {
  it("tracks and removes inflight entries", () => {
    const entry = { promise: Promise.resolve() as never, controller: new AbortController(), aborted: false };
    setInflight("test-key", entry);
    expect(getInflight("test-key")).toBe(entry);
    removeInflight("test-key", entry);
    expect(getInflight("test-key")).toBeUndefined();
  });

  it("does not remove a replaced entry", () => {
    const entry1 = { promise: Promise.resolve() as never, controller: new AbortController(), aborted: false };
    const entry2 = { promise: Promise.resolve() as never, controller: new AbortController(), aborted: false };
    setInflight("key", entry1);
    setInflight("key", entry2);
    removeInflight("key", entry1);
    expect(getInflight("key")).toBe(entry2);
  });

  it("aborts and removes a stale request so the same key can be retried", () => {
    const controller = new AbortController();
    const entry = { promise: Promise.resolve() as never, controller, aborted: false };
    setInflight("retryable-key", entry);

    abortInflight("retryable-key");

    expect(controller.signal.aborted).toBe(true);
    expect(entry.aborted).toBe(true);
    expect(getInflight("retryable-key")).toBeUndefined();
  });
});
