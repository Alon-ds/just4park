# Component Contracts

API and type contracts for just4park UI components.
Source of truth: `services/shared/schemas/` and `frontend/src/types/index.ts`.

## Search APIs

### `lotsApi.search(params)`
```typescript
{
  lat: number; lon: number; radius_m: number;
  vehicle_type: VehicleType; at: string; // ISO-8601 UTC
}
// Returns: { lots: Lot[]; partial_error: string | null }
```

### `marketplaceApi.searchListings(params)`
```typescript
{
  lat: number; lon: number; radius_m: number;
  vehicle_type: VehicleType;
  start_at: string; end_at: string; // ISO-8601 UTC
  max_price?: number; // integer agorot
}
// Returns: ListingSearchItem[]
```

## Recommendation types (search V2)

```typescript
interface RecommendedLot {
  lot_id: string; name: string; lat: number; lon: number;
  address: string | null;
  parking_arrival_at: string | null; // ISO-8601
  destination_arrival_at: string | null;
  driving: JourneyLeg; walking: JourneyLeg;
  price: PriceEstimate;
  availability: AvailabilityEvidence;
  distance_m: number;
  ranking: RankingExplanation;
}

interface JourneyLeg {
  duration_seconds: number | null;
  status: "exact" | "unavailable";
  provider: string | null;
}

interface PriceEstimate {
  total_agorot: number | null; // null = unknown; 0 = verified free
  status: "exact" | "unavailable";
  currency: string;
  breakdown_note: string | null;
}

interface AvailabilityEvidence {
  tier: LotStatus; // AVAILABLE | LIMITED | FULL | CLOSED | UNKNOWN
  source: "live" | "forecast" | "sample" | "none";
  freshness_minutes: number | null;
  is_stale: boolean;
  observed_at: string | null;
}
```

## Price display rules

- `total_agorot / 100` → ILS string with 2 decimal places, prefixed `₪`.
- `total_agorot === null` → show `he.lot.unknownCost`, never `₪0.00`.
- `total_agorot === 0` AND `status === "exact"` → show `\u05d7\u05d9\u05e0\u05dd`.
- `status === "unavailable"` → show `he.lot.unknownCost`.

## Time display rules

- All times stored and transmitted as UTC ISO-8601.
- All times displayed in `Asia/Jerusalem` timezone.
- Use `Intl.DateTimeFormat("he-IL", { timeZone: "Asia/Jerusalem" })`.
- Test with DST boundary (last Friday of October, last Friday of March in Israel).

## Origin types

```typescript
interface OriginCoords {
  lat: number;
  lon: number;
  label: string; // display label, e.g. address or "\u05de\u05d9\u05e7\u05d5\u05dd \u05e0\u05d5\u05db\u05d7\u05d9"
  source: "gps" | "manual" | "saved" | "map_pin" | "ip";
}
```

## Geolocation errors

```typescript
type GeoErrorKind =
  | "permission_denied"
  | "position_unavailable"
  | "timeout"
  | "insecure_context"
  | "unsupported";
```
Map to Hebrew messages in `he.origin.*`. Never silently fall back to IP without user opt-in.

## Appeals API

```typescript
// POST /appeals (upload file)
// Returns: Appeal

interface Appeal {
  id: string; status: AppealStatus;
  fields: Record<string, AppealField>;
  review: { deadline, route, rules, questions, warnings, can_draft };
  draft: AppealDraft | null;
  document: { content_type, size_bytes, uploaded_at, purge_after, deleted } | null;
  extraction_ok: boolean;
}

interface AppealField {
  value: string | null; confidence: number;
  uncertain: boolean; problem: string | null;
  source: "extracted" | "user";
}
```

Required fields: `ticket_number`, `authority`, `violation_date`, `violation_reason`.
Uncertain fields: show badge; `uncertain === true` requires user confirmation.
Missing fields (`value === null`): highlight visually, do not block draft if non-required.

## Routines API

```typescript
routinesApi.list()      // GET /routines → Routine[]
routinesApi.create(data) // POST /routines
routinesApi.remove(id)   // DELETE /routines/{id}
```

Suggestion matching: same day-of-week (0=Sunday) and departure within 90 minutes of now.
Never claim physical device presence from a saved routine's coordinates.
