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
  /** Simulated lot: always labelled as a demo. */
  isDemo?: boolean;
};

export type SearchQuery = {
  destination: LatLng;
  origin?: LatLng | null;
  departAt?: string | null; // ISO
  durationMinutes: number;
  radiusMeters?: number;
  parkingKind?: "public" | "private";
};

export type AuthUser = { id: string; email: string; roles: string[] };

export type ApiError = { status: number; message: string; code?: string; body?: unknown };

export type Booking = {
  id: string;
  listingId: string;
  startAt: string; // ISO, UTC
  endAt: string;
  status: string;
  paymentStatus: string;
  navLat: number;
  navLng: number;
  total: number | null;
  groupId: string | null;
};

export type AppealSummary = {
  id: string;
  status: string;
  ticketNumber: string | null;
  authority: string | null;
  violationDate: string | null; // YYYY-MM-DD
  createdAt: string;
  submissionReference: string | null;
};

export type SavedLot = {
  lotId: string;
  name: string;
  lat: number;
  lng: number;
  address: string | null;
  savedAt: string;
};

export type SavedPlaceSlot = "home" | "work";

/** A saved place: home, work or an extra place the driver named. Not the same as a saved lot. */
export type SavedPlace = {
  id: string;
  slot: SavedPlaceSlot | null;
  name: string;
  address: string;
  lat: number;
  lng: number;
};

