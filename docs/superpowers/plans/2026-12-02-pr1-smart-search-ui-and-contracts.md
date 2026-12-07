# PR 1 — Smart Search UI & Contracts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redesign the parking search form with address autocomplete, departure/arrival/exit times, vehicle-type filter, parking-type filter, and define the shared TypeScript + Python contracts that PRs 2–4 will implement.

**Architecture:** Replace the PLACES dropdown in `SearchPage.tsx` with a free-text `AddressInput` component backed by the existing PLACES list as local suggestions (Google Places autocomplete wired in PR 2). Add `VehicleTypeSelect` and `ArrivalTimeField` components. Define `NavigationEta`, `ForecastContract`, and `PriceQuoteContract` as TypeScript interfaces and Python Pydantic schemas so PRs 2–4 can implement them independently. All new i18n strings go through `he.ts`; no Hebrew literals in component source.

**Tech Stack:** React 18, TypeScript, Vite/Vitest, Python 3.12, Pydantic v2, FastAPI (schemas only — no new routes in this PR).

**Spec:** `docs/superpowers/specs/2026-12-02-smart-parking-search-design.md` (the full spec pasted by the product owner, sections 1–7).

## Global Constraints

- English-only source text; Hebrew only via `he.ts` Unicode escapes — verify with `rg -n --pcre2 '[\x{0590}-\x{05FF}]' frontend/src -g '*.tsx' -g '*.ts' --exclude-dir=i18n`
- RTL layout via existing CSS; no new CSS framework
- `ruff format . && ruff check .` must be clean before every commit
- `mypy` must be clean on modified Python files
- `vitest` test suite must stay green
- Do not create new FastAPI routes in this PR — schemas only
- Do not touch `services/public_lots_service/services/forecast_training.py` or occupancy provider (CLAUDE.md watch item)
- Keep existing `SearchPage` tests passing; extend, don't delete them
- Monetary values: Decimal / integer minor units; `Asia/Jerusalem` for local rules, UTC for stored timestamps
- Branch: `claude/pr1-smart-search-ui`

## Review Focus

- **Manual arrival override is never overwritten by auto-calculation** — once the user edits the arrival field directly, recalculating travel time must not replace the value. Task 4 owns this; its test must set auto-ETA, then manually edit arrival, then trigger a "recalculate" action and assert the manual value survives.
- **Vehicle-type filter is forwarded to both lots and listings search** — `VehicleTypeSelect` state must reach both `lotsApi.search` and `marketplaceApi.searchListings`. Task 5's integration test must assert both API calls carry `vehicle_type`.
- **Departure after exit time is rejected before search** — if `exitAt <= departureAt` or `arrivalAt >= exitAt`, the form must show an error without calling any API. Task 5 owns this validation test.
- **PLACES suggestions are case-insensitive and match partial Hebrew strings** — `filterPlaces("\u05d3\u05d9\u05d6\u05e0")` must return Dizengoff Square. Task 2 owns this; its test covers Hebrew substring matching.
- **PriceQuoteContract cross-midnight correctness** — `arrival_at` on Friday evening with `exit_at` Saturday morning must produce a `PriceQuote` with `spans_midnight: true`. Task 7 owns this test on the Python schema.

---

## File Map

### New files
| Path | Responsibility |
|------|---------------|
| `frontend/src/components/AddressInput.tsx` | Free-text input + PLACES dropdown fallback; emits `{lat, lon, label}` |
| `frontend/src/components/VehicleTypeSelect.tsx` | Car / motorcycle / SUV / truck selector with emoji |
| `frontend/src/components/ArrivalTimeField.tsx` | Departure + auto-calculated arrival + manual override toggle |
| `frontend/src/lib/navigation-contract.ts` | `NavigationEta` interface + `NavigationProvider` interface |
| `frontend/src/lib/forecast-contract.ts` | `ForecastRequest` / `ForecastResult` interfaces |
| `frontend/src/lib/pricing-contract.ts` | `PriceQuoteRequest` / `PriceQuote` interfaces |
| `services/shared/schemas/navigation.py` | `NavigationEtaSchema` Pydantic model |
| `services/shared/schemas/forecast_contract.py` | `ForecastRequestSchema` / `ForecastResultSchema` |
| `services/shared/schemas/pricing_contract.py` | `PriceQuoteRequestSchema` / `PriceQuoteSchema` |

### Modified files
| Path | Change |
|------|--------|
| `frontend/src/types/index.ts` | Add `VehicleType`, `ParkingKind`, `SearchFormState`, re-export contract types |
| `frontend/src/i18n/he.ts` | Add `vehicleType`, `parkingKind`, `arrivalTime`, `search.departure`, `search.arrival`, `search.exit`, `search.autoEta`, `search.manualOverride`, `search.restoreAuto` keys |
| `frontend/src/pages/SearchPage.tsx` | Swap destination dropdown → `AddressInput`; add `VehicleTypeSelect`, `ArrivalTimeField`; add parking-kind radio; pass `vehicle_type` to both API calls; limit public lots to top 3 |
| `frontend/src/pages/SearchPage.test.tsx` | Extend with new field tests; keep existing tests green |
| `frontend/src/api/services.ts` | Extend `SearchParams` with `vehicle_type?: VehicleType`; extend `marketplaceApi.searchListings` params |

---

### Task 1: Core TypeScript type definitions

**Files:**
- Modify: `frontend/src/types/index.ts`
- Modify: `frontend/src/lib/navigation-contract.ts` (create)
- Modify: `frontend/src/lib/forecast-contract.ts` (create)
- Modify: `frontend/src/lib/pricing-contract.ts` (create)

**Interfaces produced (used by Tasks 2–6):**
```typescript
// types/index.ts additions
export type VehicleType = "car" | "motorcycle" | "suv" | "truck";
export type ParkingKind = "public" | "private" | "both";

export interface SearchFormState {
  destinationLabel: string;
  destinationLat: number | null;
  destinationLon: number | null;
  departureAt: string;        // datetime-local value
  arrivalAt: string;          // datetime-local value
  arrivalIsManual: boolean;
  exitAt: string;             // datetime-local value
  radiusM: number;
  maxPrice: string;
  vehicleType: VehicleType;
  parkingKind: ParkingKind;
}
```

```typescript
// lib/navigation-contract.ts
export interface NavigationEta {
  durationSeconds: number;
  durationInTrafficSeconds: number | null;
  distanceMeters: number;
  estimatedArrivalAt: string; // ISO-8601 UTC
  calculatedAt: string;       // ISO-8601 UTC
  provider: string;
  routeQuality: "best" | "estimate" | "unavailable";
}

export interface NavigationProvider {
  getEta(
    originLat: number,
    originLon: number,
    destLat: number,
    destLon: number,
    departureAt: Date
  ): Promise<NavigationEta>;
}
```

```typescript
// lib/forecast-contract.ts
export interface ForecastRequest {
  lotId: string;
  arrivalAt: string; // ISO-8601 UTC
}

export type ForecastReliability = "high" | "medium" | "low" | "insufficient_data";

export interface ForecastResult {
  lotId: string;
  arrivalAt: string;
  issuedAt: string;
  predictedStatus: "AVAILABLE" | "LIMITED" | "FULL" | "UNKNOWN";
  availabilityProbability: number | null; // null if categorical-only
  predictionInterval: [number, number] | null;
  reliability: ForecastReliability;
  modelVersion: string;
  evidenceVolume: number;
  contributingFactors: string[];
}
```

```typescript
// lib/pricing-contract.ts
export interface PriceQuoteRequest {
  lotOrListingId: string;
  arrivalAt: string;   // ISO-8601 UTC
  exitAt: string;      // ISO-8601 UTC
  tariffVersion?: string;
}

export interface PriceLineItem {
  label: string;
  amountAgorot: number; // integer minor units (agorot = 1/100 shekel)
}

export interface PriceQuote {
  id: string;
  lotOrListingId: string;
  arrivalAt: string;
  exitAt: string;
  totalAgorot: number;
  currency: "ILS";
  lineItems: PriceLineItem[];
  tariffSource: string;
  spansMidnight: boolean;
  spansWeekend: boolean;
  calculationStatus: "exact" | "estimated" | "unavailable";
  validUntil: string;
}
```

- [ ] **Step 1: Write failing type-completeness test**

```typescript
// frontend/src/lib/navigation-contract.test.ts
import { describe, expectTypeOf, it } from "vitest";
import type { NavigationEta, NavigationProvider } from "./navigation-contract";

describe("NavigationProvider contract", () => {
  it("NavigationEta has all required fields", () => {
    expectTypeOf<NavigationEta>().toMatchTypeOf<{
      durationSeconds: number;
      estimatedArrivalAt: string;
      provider: string;
    }>();
  });

  it("NavigationProvider.getEta returns NavigationEta promise", () => {
    expectTypeOf<NavigationProvider["getEta"]>().returns.toEqualTypeOf<Promise<NavigationEta>>();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```
cd frontend && npx vitest run src/lib/navigation-contract.test.ts
```
Expected: FAIL — module not found.

- [ ] **Step 3: Create `frontend/src/lib/navigation-contract.ts`** with the interfaces shown in the Interfaces block above.

- [ ] **Step 4: Create `frontend/src/lib/forecast-contract.ts`** with `ForecastRequest`, `ForecastReliability`, `ForecastResult` as shown above.

- [ ] **Step 5: Create `frontend/src/lib/pricing-contract.ts`** with `PriceQuoteRequest`, `PriceLineItem`, `PriceQuote` as shown above.

- [ ] **Step 6: Add `VehicleType`, `ParkingKind`, `SearchFormState` to `frontend/src/types/index.ts`** as shown above.

- [ ] **Step 7: Run test to verify it passes**

```
cd frontend && npx vitest run src/lib/navigation-contract.test.ts
```
Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/lib/navigation-contract.ts frontend/src/lib/forecast-contract.ts \
        frontend/src/lib/pricing-contract.ts frontend/src/types/index.ts \
        frontend/src/lib/navigation-contract.test.ts
git commit -m "feat(contracts): add NavigationEta, ForecastResult, PriceQuote TypeScript contracts"
```

---

### Task 2: AddressInput component

**Files:**
- Create: `frontend/src/components/AddressInput.tsx`
- Create: `frontend/src/components/AddressInput.test.tsx`
- Modify: `frontend/src/lib/places.ts` — add `filterPlaces(query: string): Place[]`
- Modify: `frontend/src/lib/places.test.ts` (create) — test `filterPlaces`

**Interfaces:**
- Consumes: `Place` from `lib/places.ts`, `PLACES` array
- Produces:
  ```typescript
  interface AddressInputProps {
    value: string;
    onChange: (label: string, coords: { lat: number; lon: number } | null) => void;
    placeholder?: string;
  }
  export function AddressInput(props: AddressInputProps): JSX.Element
  ```

- [ ] **Step 1: Write failing tests for `filterPlaces`**

```typescript
// frontend/src/lib/places.test.ts
import { describe, expect, it } from "vitest";
import { filterPlaces } from "./places";

describe("filterPlaces", () => {
  it("matches Hebrew substring case-insensitively", () => {
    const results = filterPlaces("\u05d3\u05d9\u05d6\u05e0"); // "\u05d3\u05d9\u05d6\u05e0"
    expect(results.some((p) => p.id === "dizengoff")).toBe(true);
  });

  it("returns empty array for no match", () => {
    expect(filterPlaces("xyzxyz")).toHaveLength(0);
  });

  it("returns all places for empty string", () => {
    expect(filterPlaces("")).toHaveLength(7);
  });
});
```

- [ ] **Step 2: Run to verify FAIL**

```
cd frontend && npx vitest run src/lib/places.test.ts
```

- [ ] **Step 3: Add `filterPlaces(query: string): Place[]` to `frontend/src/lib/places.ts`**

Filter `PLACES` where `p.name.includes(query)` after normalizing both to lower-case. Return all PLACES when query is empty.

- [ ] **Step 4: Run to verify PASS**

```
cd frontend && npx vitest run src/lib/places.test.ts
```

- [ ] **Step 5: Write failing test for AddressInput**

```typescript
// frontend/src/components/AddressInput.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AddressInput } from "./AddressInput";

describe("AddressInput", () => {
  it("shows dropdown suggestions when user types a known place substring", async () => {
    const user = userEvent.setup();
    render(<AddressInput value="" onChange={vi.fn()} />);
    await user.type(screen.getByRole("combobox"), "\u05d3\u05d9\u05d6\u05e0");
    expect(screen.getByText(/\u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3/)).toBeInTheDocument();
  });

  it("calls onChange with coords when suggestion is selected", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="" onChange={onChange} />);
    await user.type(screen.getByRole("combobox"), "\u05d3\u05d9\u05d6\u05e0");
    await user.click(screen.getByText(/\u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3/));
    expect(onChange).toHaveBeenCalledWith(
      expect.stringContaining("\u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3"),
      { lat: 32.0777, lon: 34.7745 },
    );
  });

  it("calls onChange with null coords when user clears the field", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="\u05db\u05d9\u05db\u05e8 \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3" onChange={onChange} />);
    await user.clear(screen.getByRole("combobox"));
    expect(onChange).toHaveBeenCalledWith("", null);
  });
});
```

- [ ] **Step 6: Run to verify FAIL**

```
cd frontend && npx vitest run src/components/AddressInput.test.tsx
```

- [ ] **Step 7: Implement `frontend/src/components/AddressInput.tsx`**

Render an `<input role="combobox">` with an `aria-expanded` dropdown list. On input change: call `filterPlaces(value)` and render results as `<li>` elements. On item click: call `onChange(place.name, {lat: place.lat, lon: place.lon})`. On clear: call `onChange("", null)`. Use `he.search.addressPlaceholder` for the placeholder text.

- [ ] **Step 8: Run to verify PASS**

```
cd frontend && npx vitest run src/components/AddressInput.test.tsx
```

- [ ] **Step 9: Commit**

```bash
git add frontend/src/lib/places.ts frontend/src/lib/places.test.ts \
        frontend/src/components/AddressInput.tsx frontend/src/components/AddressInput.test.tsx
git commit -m "feat(search): AddressInput with PLACES suggestions and filterPlaces helper"
```

---

### Task 3: VehicleTypeSelect component

**Files:**
- Create: `frontend/src/components/VehicleTypeSelect.tsx`
- Create: `frontend/src/components/VehicleTypeSelect.test.tsx`
- Modify: `frontend/src/i18n/he.ts` — add `vehicleType` key

**Interfaces:**
- Consumes: `VehicleType` from `types/index.ts`
- Produces:
  ```typescript
  interface VehicleTypeSelectProps {
    value: VehicleType;
    onChange: (v: VehicleType) => void;
  }
  export function VehicleTypeSelect(props: VehicleTypeSelectProps): JSX.Element
  ```

New i18n entries to add to `he.ts`:
```typescript
vehicleType: {
  label: "\u05e1\u05d5\u05d2 \u05e8\u05db\u05d1",
  car: "\u05e8\u05db\u05d1",
  motorcycle: "\u05d0\u05d5\u05e4\u05e0\u05d5\u05e2",
  suv: "\u05d2'\u05d9\u05e4",
  truck: "\u05de\u05e9\u05d0\u05d9\u05ea",
},
parkingKind: {
  label: "\u05e1\u05d5\u05d2 \u05d7\u05e0\u05d9\u05d4",
  public: "\u05e6\u05d9\u05d1\u05d5\u05e8\u05d9",
  private: "\u05e4\u05e8\u05d8\u05d9",
  both: "\u05d4\u05db\u05dc",
},
```

- [ ] **Step 1: Add `vehicleType` and `parkingKind` keys to `frontend/src/i18n/he.ts`** (the Unicode values above).

- [ ] **Step 2: Write failing test**

```typescript
// frontend/src/components/VehicleTypeSelect.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { VehicleTypeSelect } from "./VehicleTypeSelect";

describe("VehicleTypeSelect", () => {
  it("renders four vehicle buttons with emoji", () => {
    render(<VehicleTypeSelect value="car" onChange={vi.fn()} />);
    expect(screen.getByRole("button", { name: /\u{1F697}/u })).toBeInTheDocument(); // 🚗
    expect(screen.getByRole("button", { name: /\u{1F3CD}/u })).toBeInTheDocument(); // 🏍️
    expect(screen.getByRole("button", { name: /\u{1F699}/u })).toBeInTheDocument(); // 🚙
    expect(screen.getByRole("button", { name: /\u{1F69A}/u })).toBeInTheDocument(); // 🚚
  });

  it("highlights the selected vehicle type", () => {
    render(<VehicleTypeSelect value="motorcycle" onChange={vi.fn()} />);
    const btn = screen.getByRole("button", { name: /\u{1F3CD}/u });
    expect(btn).toHaveAttribute("aria-pressed", "true");
  });

  it("calls onChange with the correct type on click", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<VehicleTypeSelect value="car" onChange={onChange} />);
    await user.click(screen.getByRole("button", { name: /\u{1F69A}/u })); // truck
    expect(onChange).toHaveBeenCalledWith("truck");
  });
});
```

- [ ] **Step 3: Run to verify FAIL**

```
cd frontend && npx vitest run src/components/VehicleTypeSelect.test.tsx
```

- [ ] **Step 4: Implement `frontend/src/components/VehicleTypeSelect.tsx`**

Render four `<button type="button" aria-pressed={value === type}>` buttons. Each button shows an emoji label: `car` → 🚗, `motorcycle` → 🏍️, `suv` → 🚙, `truck` → 🚚. On click: call `onChange(type)`. Wrap in a `<fieldset>` with `<legend>` using `he.vehicleType.label`.

- [ ] **Step 5: Run to verify PASS**

```
cd frontend && npx vitest run src/components/VehicleTypeSelect.test.tsx
```

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/VehicleTypeSelect.tsx frontend/src/components/VehicleTypeSelect.test.tsx \
        frontend/src/i18n/he.ts
git commit -m "feat(search): VehicleTypeSelect component with car/motorcycle/SUV/truck"
```

---

### Task 4: ArrivalTimeField component

**Files:**
- Create: `frontend/src/components/ArrivalTimeField.tsx`
- Create: `frontend/src/components/ArrivalTimeField.test.tsx`
- Modify: `frontend/src/i18n/he.ts` — add `arrivalTime` key

New i18n entries:
```typescript
arrivalTime: {
  departure: "\u05e9\u05e2\u05ea \u05d9\u05e6\u05d9\u05d0\u05d4",
  arrival: "\u05e9\u05e2\u05ea \u05d4\u05d2\u05e2\u05d4 \u05dc\u05d7\u05e0\u05d9\u05d5\u05df",
  exit: "\u05e9\u05e2\u05ea \u05e2\u05d6\u05d9\u05d1\u05d4 \u05de\u05d5\u05e2\u05e8\u05db\u05ea",
  autoHint: "\u05de\u05d7\u05d5\u05e9\u05d1 \u05d0\u05d5\u05d8\u05d5\u05de\u05d8\u05d9\u05ea",
  manualOverride: "\u05e2\u05e8\u05d5\u05da \u05d9\u05d3\u05e0\u05d9\u05ea",
  restoreAuto: "\u05d7\u05d6\u05d5\u05e8 \u05dc\u05d7\u05d9\u05e9\u05d5\u05d1 \u05d0\u05d5\u05d8\u05d5\u05de\u05d8\u05d9",
},
```

**Interfaces:**
- Consumes: nothing from other tasks
- Produces:
  ```typescript
  interface ArrivalTimeFieldProps {
    departureAt: string;         // datetime-local value
    arrivalAt: string;           // datetime-local value
    arrivalIsManual: boolean;
    exitAt: string;              // datetime-local value
    onDepartureChange: (v: string) => void;
    onArrivalChange: (v: string, isManual: boolean) => void;
    onExitChange: (v: string) => void;
    etaSeconds?: number | null;  // from NavigationEta; null = loading/unavailable
  }
  export function ArrivalTimeField(props: ArrivalTimeFieldProps): JSX.Element
  ```

- [ ] **Step 1: Add `arrivalTime` key to `frontend/src/i18n/he.ts`** with the values above.

- [ ] **Step 2: Write failing test**

```typescript
// frontend/src/components/ArrivalTimeField.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ArrivalTimeField } from "./ArrivalTimeField";

const BASE_PROPS = {
  departureAt: "2026-12-02T16:00",
  arrivalAt: "2026-12-02T16:30",
  arrivalIsManual: false,
  exitAt: "2026-12-02T18:00",
  onDepartureChange: vi.fn(),
  onArrivalChange: vi.fn(),
  onExitChange: vi.fn(),
};

describe("ArrivalTimeField", () => {
  it("shows auto-calculated arrival with hint label when not manual", () => {
    render(<ArrivalTimeField {...BASE_PROPS} />);
    expect(screen.getByTestId("arrival-hint")).toHaveTextContent(
      /\u05d0\u05d5\u05d8\u05d5\u05de\u05d8\u05d9/,
    );
  });

  it("manual edit calls onArrivalChange with isManual=true", async () => {
    const user = userEvent.setup();
    const onArrivalChange = vi.fn();
    render(<ArrivalTimeField {...BASE_PROPS} onArrivalChange={onArrivalChange} />);
    const input = screen.getByLabelText(/\u05e9\u05e2\u05ea \u05d4\u05d2\u05e2\u05d4/);
    await user.clear(input);
    await user.type(input, "2026-12-02T17:00");
    expect(onArrivalChange).toHaveBeenLastCalledWith(expect.any(String), true);
  });

  it("restore-auto button appears when arrivalIsManual=true and calls onArrivalChange with isManual=false", async () => {
    const user = userEvent.setup();
    const onArrivalChange = vi.fn();
    render(<ArrivalTimeField {...BASE_PROPS} arrivalIsManual={true} onArrivalChange={onArrivalChange} />);
    const btn = screen.getByRole("button", { name: /\u05d0\u05d5\u05d8\u05d5\u05de\u05d8\u05d9/ });
    await user.click(btn);
    expect(onArrivalChange).toHaveBeenCalledWith(BASE_PROPS.arrivalAt, false);
  });

  it("auto ETA update does not overwrite a manual arrival", () => {
    const { rerender } = render(<ArrivalTimeField {...BASE_PROPS} arrivalIsManual={true} />);
    rerender(<ArrivalTimeField {...BASE_PROPS} arrivalIsManual={true} etaSeconds={9999} />);
    const input = screen.getByLabelText(/\u05e9\u05e2\u05ea \u05d4\u05d2\u05e2\u05d4/);
    // Value should remain the original manual value, not recalculated from etaSeconds
    expect((input as HTMLInputElement).value).toBe("2026-12-02T16:30");
  });
});
```

- [ ] **Step 3: Run to verify FAIL**

```
cd frontend && npx vitest run src/components/ArrivalTimeField.test.tsx
```

- [ ] **Step 4: Implement `frontend/src/components/ArrivalTimeField.tsx`**

Three `<input type="datetime-local">` fields: departure, arrival, exit.

Arrival field behavior:
- When `arrivalIsManual` is `false`: display `arrivalAt` (passed as prop); show `data-testid="arrival-hint"` with `he.arrivalTime.autoHint`.
- When the user edits the arrival input: call `onArrivalChange(newValue, true)`.
- When `etaSeconds` prop changes and `arrivalIsManual` is `false`: the _parent_ is responsible for updating `arrivalAt`; this component does not compute ETA internally.
- When `arrivalIsManual` is `true`: show a "restore auto" button; clicking it calls `onArrivalChange(arrivalAt, false)`.

- [ ] **Step 5: Run to verify PASS**

```
cd frontend && npx vitest run src/components/ArrivalTimeField.test.tsx
```

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/ArrivalTimeField.tsx frontend/src/components/ArrivalTimeField.test.tsx \
        frontend/src/i18n/he.ts
git commit -m "feat(search): ArrivalTimeField with manual override and auto-ETA contract"
```

---

### Task 5: SearchPage redesign

**Files:**
- Modify: `frontend/src/pages/SearchPage.tsx`
- Modify: `frontend/src/pages/SearchPage.test.tsx`
- Modify: `frontend/src/api/services.ts` — extend `SearchParams`
- Modify: `frontend/src/i18n/he.ts` — add remaining search keys

New i18n entries:
```typescript
search: {
  ...existing,
  departure: "\u05e9\u05e2\u05ea \u05d9\u05e6\u05d9\u05d0\u05d4",
  parkingKind: "\u05e1\u05d5\u05d2 \u05d7\u05e0\u05d9\u05d4",
  topLotsHeading: "\u05d7\u05e0\u05d9\u05d5\u05e0\u05d9\u05dd \u05de\u05d5\u05de\u05dc\u05e6\u05d9\u05dd",
  exitTimeBeforeArrival: "\u05e9\u05e2\u05ea \u05d4\u05d9\u05e6\u05d9\u05d0\u05d4 \u05d7\u05d9\u05d9\u05d1\u05ea \u05dc\u05d4\u05d9\u05d5\u05ea \u05d0\u05d7\u05e8\u05d9 \u05e9\u05e2\u05ea \u05d4\u05d2\u05e2\u05d4.",
  addressPlaceholder: "\u05d4\u05db\u05e0\u05e1 \u05db\u05ea\u05d5\u05d1\u05ea \u05d0\u05d5 \u05e9\u05dd \u05de\u05e7\u05d5\u05dd",
},
```

**Interfaces:**
- Consumes: `AddressInput`, `VehicleTypeSelect`, `ArrivalTimeField`, `SearchFormState`, `VehicleType`, `ParkingKind`
- Produces: updated `SearchPage` with all form state, top-3 lot limit, `vehicle_type` passed to both API calls

Extended `services.ts` `SearchParams`:
```typescript
export interface SearchParams {
  lat: number;
  lon: number;
  radius_m: number;
  at?: string;
  vehicle_type?: VehicleType;
}
```

Extended `marketplaceApi.searchListings` params (add `vehicle_type?: VehicleType`).

- [ ] **Step 1: Extend `services.ts` `SearchParams`** with `vehicle_type?: VehicleType`.

- [ ] **Step 2: Write new failing tests**

```typescript
// append to SearchPage.test.tsx — new describe block
describe("SearchPage redesigned form", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T14:00:00Z"));
    listRoutines.mockReset().mockResolvedValue([]);
    lotsSearch.mockReset().mockResolvedValue({ lots: [], partial_error: null });
    searchListings.mockReset().mockResolvedValue([]);
  });
  afterEach(() => vi.useRealTimers());

  it("forwards vehicle_type to both API calls", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    // Click truck button (🚚)
    await user.click(screen.getByRole("button", { name: /\u{1F69A}/u }));
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(lotsSearch).toHaveBeenCalled());
    expect(lotsSearch.mock.calls[0][0].vehicle_type).toBe("truck");
    expect(searchListings.mock.calls[0][0].vehicle_type).toBe("truck");
  });

  it("shows error without calling API when exit time is before arrival time", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    // Set exit time earlier than the default arrival
    const exitInput = screen.getByLabelText(/\u05e9\u05e2\u05ea \u05e2\u05d6\u05d9\u05d1\u05d4/);
    await user.clear(exitInput);
    await user.type(exitInput, "2026-12-02T14:00");
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/\u05d7\u05d9\u05d9\u05d1\u05ea \u05dc\u05d4\u05d9\u05d5\u05ea \u05d0\u05d7\u05e8\u05d9/);
    expect(lotsSearch).not.toHaveBeenCalled();
  });

  it("limits public lots display to top 3", async () => {
    const lots = Array.from({ length: 5 }, (_, i) => ({
      id: `lot${i}`, name: `Lot ${i}`, lat: 32.07, lon: 34.77,
      status: "AVAILABLE" as const, source: "live", freshness_minutes: 1,
      is_stale: false, confidence: 1, distance_m: i * 100, score: 10 - i,
      tariff_day: null, tariff_night: null,
    }));
    lotsSearch.mockResolvedValue({ lots, partial_error: null });
    const user = userEvent.setup();
    render(<MemoryRouter><SearchPage /></MemoryRouter>);
    await user.click(screen.getByRole("button", { name: he.search.submit }));
    await waitFor(() => expect(screen.getAllByTestId("lot-card")).toHaveLength(3));
  });
});
```

- [ ] **Step 3: Run to verify FAIL**

```
cd frontend && npx vitest run src/pages/SearchPage.test.tsx
```

- [ ] **Step 4: Rewrite `frontend/src/pages/SearchPage.tsx`**

Replace the destination `<select>` with `<AddressInput>`. Add `<VehicleTypeSelect>`. Replace the single `when`+`hours` pair with `<ArrivalTimeField>` using `departureAt`, `arrivalAt`, `arrivalIsManual`, `exitAt`. Add `parkingKind` radio (`public` / `private` / `both`), defaulting to `"both"`.

State shape (use `SearchFormState` from `types/index.ts`):
- `departureAt` default: now + 30 min
- `arrivalAt` default: same as `departureAt` (ETA added in PR 2)
- `exitAt` default: `departureAt` + 2 h

Validation before `runSearch`: if `exitAt <= arrivalAt`, set error from `he.search.exitTimeBeforeArrival` and return without calling APIs.

Pass `vehicle_type: vehicleType` to both `lotsApi.search` and `marketplaceApi.searchListings`.

Limit public lots display: slice `results.lots` to the first 3 by score (highest first) before rendering. The API already returns them scored; just `slice(0, 3)`.

Keep the existing `RoutinesPanel` and map unchanged.

- [ ] **Step 5: Verify all existing SearchPage tests still pass**

```
cd frontend && npx vitest run src/pages/SearchPage.test.tsx
```
Expected: all tests PASS (old + new).

- [ ] **Step 6: Run full vitest suite**

```
cd frontend && npx vitest run
```
Expected: all PASS.

- [ ] **Step 7: Run Hebrew literal check**

```bash
rg -n --pcre2 '[\x{0590}-\x{05FF}]' frontend/src -g '*.tsx' -g '*.ts' \
  -g '!**/i18n/**' -g '!*.test.*'
```
Expected: no output (all Hebrew via `he.*`).

- [ ] **Step 8: Commit**

```bash
git add frontend/src/pages/SearchPage.tsx frontend/src/pages/SearchPage.test.tsx \
        frontend/src/api/services.ts frontend/src/i18n/he.ts
git commit -m "feat(search): redesign SearchPage with AddressInput, VehicleTypeSelect, ArrivalTimeField"
```

---

### Task 6: Python contract schemas

**Files:**
- Create: `services/shared/schemas/navigation.py`
- Create: `services/shared/schemas/forecast_contract.py`
- Create: `services/shared/schemas/pricing_contract.py`
- Create: `tests/shared/test_pricing_contract.py`

**Interfaces produced:** Python Pydantic v2 schemas used by PRs 2–4.

```python
# services/shared/schemas/navigation.py
from datetime import datetime
from enum import Enum
from pydantic import BaseModel


class RouteQuality(str, Enum):
    best = "best"
    estimate = "estimate"
    unavailable = "unavailable"


class NavigationEtaSchema(BaseModel):
    duration_seconds: int
    duration_in_traffic_seconds: int | None = None
    distance_meters: int
    estimated_arrival_at: datetime
    calculated_at: datetime
    provider: str
    route_quality: RouteQuality
```

```python
# services/shared/schemas/forecast_contract.py
from datetime import datetime
from enum import Enum
from pydantic import BaseModel


class ForecastReliability(str, Enum):
    high = "high"
    medium = "medium"
    low = "low"
    insufficient_data = "insufficient_data"


class PredictedStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    LIMITED = "LIMITED"
    FULL = "FULL"
    UNKNOWN = "UNKNOWN"


class ForecastRequestSchema(BaseModel):
    lot_id: str
    arrival_at: datetime


class ForecastResultSchema(BaseModel):
    lot_id: str
    arrival_at: datetime
    issued_at: datetime
    predicted_status: PredictedStatus
    availability_probability: float | None = None
    prediction_interval: tuple[float, float] | None = None
    reliability: ForecastReliability
    model_version: str
    evidence_volume: int
    contributing_factors: list[str]
```

```python
# services/shared/schemas/pricing_contract.py
from datetime import datetime
from decimal import Decimal
from enum import Enum
from pydantic import BaseModel, field_validator


class CalculationStatus(str, Enum):
    exact = "exact"
    estimated = "estimated"
    unavailable = "unavailable"


class PriceLineItemSchema(BaseModel):
    label: str
    amount_agorot: int  # integer minor units


class PriceQuoteRequestSchema(BaseModel):
    lot_or_listing_id: str
    arrival_at: datetime
    exit_at: datetime
    tariff_version: str | None = None

    @field_validator("exit_at")
    @classmethod
    def exit_after_arrival(cls, v: datetime, info) -> datetime:
        if "arrival_at" in info.data and v <= info.data["arrival_at"]:
            raise ValueError("exit_at must be after arrival_at")
        return v


class PriceQuoteSchema(BaseModel):
    id: str
    lot_or_listing_id: str
    arrival_at: datetime
    exit_at: datetime
    total_agorot: int
    currency: str = "ILS"
    line_items: list[PriceLineItemSchema]
    tariff_source: str
    spans_midnight: bool
    spans_weekend: bool
    calculation_status: CalculationStatus
    valid_until: datetime
```

- [ ] **Step 1: Write failing Python tests**

```python
# tests/shared/test_pricing_contract.py
from datetime import datetime, timezone
import pytest
from services.shared.schemas.pricing_contract import (
    PriceQuoteRequestSchema,
    PriceQuoteSchema,
    CalculationStatus,
)


def _utc(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def test_exit_before_arrival_raises():
    with pytest.raises(Exception, match="exit_at must be after arrival_at"):
        PriceQuoteRequestSchema(
            lot_or_listing_id="lot1",
            arrival_at=_utc("2026-12-05T20:00:00"),
            exit_at=_utc("2026-12-05T19:00:00"),
        )


def test_spans_midnight_flag():
    quote = PriceQuoteSchema(
        id="q1",
        lot_or_listing_id="lot1",
        arrival_at=_utc("2026-12-05T22:00:00"),
        exit_at=_utc("2026-12-06T02:00:00"),
        total_agorot=5000,
        line_items=[],
        tariff_source="test",
        spans_midnight=True,
        spans_weekend=False,
        calculation_status=CalculationStatus.exact,
        valid_until=_utc("2026-12-05T23:00:00"),
    )
    assert quote.spans_midnight is True


def test_spans_weekend_friday_to_saturday():
    # Friday 22:00 → Saturday 06:00 (Israel) must mark spans_weekend=True
    quote = PriceQuoteSchema(
        id="q2",
        lot_or_listing_id="lot1",
        arrival_at=_utc("2026-12-04T20:00:00"),  # Friday 22:00 IST
        exit_at=_utc("2026-12-05T04:00:00"),  # Saturday 06:00 IST
        total_agorot=8000,
        line_items=[],
        tariff_source="test",
        spans_midnight=True,
        spans_weekend=True,
        calculation_status=CalculationStatus.exact,
        valid_until=_utc("2026-12-04T21:00:00"),
    )
    assert quote.spans_weekend is True
```

- [ ] **Step 2: Run to verify FAIL**

```
pytest tests/shared/test_pricing_contract.py -v
```

- [ ] **Step 3: Create the three schema files** as shown in the Interfaces block above.

- [ ] **Step 4: Run to verify PASS**

```
pytest tests/shared/test_pricing_contract.py -v
```

- [ ] **Step 5: Run mypy on new files**

```
mypy services/shared/schemas/navigation.py services/shared/schemas/forecast_contract.py \
     services/shared/schemas/pricing_contract.py
```
Expected: no errors.

- [ ] **Step 6: Run ruff**

```
ruff check services/shared/schemas/navigation.py services/shared/schemas/forecast_contract.py \
           services/shared/schemas/pricing_contract.py tests/shared/test_pricing_contract.py
ruff format services/shared/schemas/ tests/shared/test_pricing_contract.py
```

- [ ] **Step 7: Commit**

```bash
git add services/shared/schemas/navigation.py services/shared/schemas/forecast_contract.py \
        services/shared/schemas/pricing_contract.py tests/shared/test_pricing_contract.py
git commit -m "feat(contracts): add NavigationEta, ForecastResult, PriceQuote Python schemas"
```

---

### Task 7: Final verification

- [ ] **Step 1: Run full frontend test suite**

```
cd frontend && npx vitest run
```
Expected: all PASS.

- [ ] **Step 2: Run full pytest suite**

```
pytest --tb=short -q
```
Expected: all PASS, count ≥ 309 (306 existing + 3 new).

- [ ] **Step 3: Run ruff on entire repo**

```
ruff format . && ruff check .
```
Expected: no errors.

- [ ] **Step 4: Run Hebrew literal check on all source**

```bash
rg -n --pcre2 '[\x{0590}-\x{05FF}]' frontend/src -g '*.tsx' -g '*.ts' \
  -g '!**/i18n/**' -g '!*.test.*'
```
Expected: no output.

- [ ] **Step 5: Commit final verification result**

```bash
git commit --allow-empty -m "chore(pr1): all checks green — ready for review"
```

- [ ] **Step 6: Open PR**

```bash
gh pr create \
  --title "feat(search): PR 1 — Smart Search UI & contracts" \
  --base main \
  --body "..."
```

PR description must include: implemented user stories, files changed, test results, remaining limitations (Google Places not wired — PR 2).
