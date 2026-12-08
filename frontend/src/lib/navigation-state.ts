import type { AxiosError } from "axios";

export type NavigationStatus =
  | "idle"
  | "calculating"
  | "success"
  | "stale"
  | "manual_override"
  | "provider_unavailable"
  | "provider_timeout"
  | "rate_limited"
  | "budget_exhausted"
  | "authentication_failure"
  | "invalid_input";

export interface NavigationResult {
  status: NavigationStatus;
  key: string;
  arrivalAt: string;
  departureAt?: string;
  durationSeconds: number;
  source: string;
  computedAt: string;
  trafficAvailable: boolean;
}

interface BackendErrorBody {
  error?: { code?: string; message?: string; details?: unknown };
}

export function classifyNavigationError(err: unknown): NavigationStatus {
  const axErr = err as AxiosError<BackendErrorBody> | undefined;
  const code = axErr?.response?.data?.error?.code;
  if (code === "ROUTES_BUDGET_EXHAUSTED") return "budget_exhausted";
  if (code === "ROUTES_RATE_LIMITED") return "rate_limited";
  if (code === "ROUTES_DISABLED") return "provider_unavailable";
  if (code === "ROUTES_TIMEOUT") return "provider_timeout";
  if (code === "ROUTES_UNAVAILABLE") return "provider_unavailable";
  const status = axErr?.response?.status;
  if (status === 401 || status === 403) return "authentication_failure";
  if (status === 422) return "invalid_input";
  if (status === 429) return "rate_limited";
  return "provider_unavailable";
}

export function getNavigationDiagnostic(err: unknown): string | null {
  if (!import.meta.env.DEV) return null;
  const axErr = err as AxiosError<BackendErrorBody> | undefined;
  const details = axErr?.response?.data?.error?.details;
  if (!details || typeof details !== "object") return null;
  const { diagnostic_code, correlation_id } = details as Record<string, unknown>;
  if (
    typeof diagnostic_code !== "string" ||
    !/^[A-Z0-9_]{1,64}$/.test(diagnostic_code) ||
    typeof correlation_id !== "string" ||
    !/^[a-f0-9]{32}$/.test(correlation_id)
  ) {
    return null;
  }
  return `${diagnostic_code} · ${correlation_id}`;
}

export function etaRequestKey(
  origin: { lat: number; lon: number },
  dest: { lat: number; lon: number },
  departureLocal: string,
): string {
  return `${origin.lat},${origin.lon}|${dest.lat},${dest.lon}|${departureLocal}`;
}

type InflightEntry = { promise: Promise<NavigationResult>; aborted: boolean };

const inflight = new Map<string, InflightEntry>();

export function getInflight(key: string): InflightEntry | undefined {
  return inflight.get(key);
}

export function setInflight(key: string, entry: InflightEntry): void {
  inflight.set(key, entry);
}

export function removeInflight(key: string, entry: InflightEntry): void {
  if (inflight.get(key) === entry) inflight.delete(key);
}
