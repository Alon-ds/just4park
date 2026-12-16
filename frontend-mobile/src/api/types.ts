export type LatLng = { lat: number; lng: number };

/** What the mobile screens render. Built from the backend responses by `adapters.ts`. */
export type Lot = {
  id: string;
  name: string;
  address?: string;
  lat: number;
  lng: number;
  status: "AVAILABLE" | "LIMITED" | "ALMOST_FULL" | "FULL" | "UNKNOWN" | "CLOSED";
  availableNow?: number | null;
  capacity?: number | null;
  predicted?: { atArrival?: number; confidence?: "low" | "medium" | "high" } | null;
  price?: { total?: number; currency?: string; isEstimated?: boolean } | null;
  driveMinutes?: number | null;
  walkMinutes?: number | null;
  walkDistanceM?: number | null;
  tariff?: { label: string; value: string }[] | null;
  isPrivate?: boolean;
};

export type SearchQuery = {
  destination: LatLng;
  origin?: LatLng | null;
  departAt?: string | null; // ISO
  durationMinutes: number;
  radiusMeters?: number;
};

export type AuthUser = { id: string; email: string; roles: string[] };

export type ApiError = { status: number; message: string; code?: string; body?: unknown };
