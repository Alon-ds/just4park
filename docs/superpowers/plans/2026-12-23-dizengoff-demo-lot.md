> Superseded by [the Dizengoff 95 demo lot design](../specs/2026-12-23-dizengoff-95-demo-lot-design.md): the lot is a database record, not a client-side injection.

# Dizengoff Square Demo Lot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show the neighbourhood-lot simulation (500 spots) as a municipal-style public lot at Dizengoff Square in search results (map pin + recommendations), with one shared free-ratio status rule.

**Architecture:** A client-side demo lot is built from simulation counts (live CV poll, else recorded timeline loop) and prepended to the lot recommendations in `SearchPage`. Status comes from one pure function `statusFromCounts`; the backend gate counter gets the same threshold.

**Tech Stack:** React + TypeScript + vitest (frontend), Python + pytest (`services/public_lots_service`).

**Spec:** `docs/superpowers/specs/2026-12-23-dizengoff-demo-lot-design.md`

## Global Constraints

- Work only in `/Users/alon/just4park` on branch `devloper`; never touch `main1`, `main-1`, `main`.
- Rule everywhere: free > 25% of capacity = AVAILABLE; 0 < free <= 25% = LIMITED; free = 0 = FULL.
- No DB lot, no seed, no backend search/ranking change, no new marker colour (use existing `MARKER_COLORS` status colours, never `PRIVATE`).
- Demo lot: name "חניון שכונתי (הדמיה)", address "כיכר דיזנגוף, תל אביב", lat 32.0780, lon 34.7745, id `demo-neighbourhood-lot`.
- Shown text: "{free} פנויות מתוך {total} ({pct}% פנוי)", pct = round(free/total*100).
- Do not commit unless the owner asks (repo policy); the commit steps below are staged for when they do.

## Review Focus

- Total 0 or null counts: no division by zero, demo lot hidden, no "NaN%".
- Exactly 25% free (125/500) is LIMITED; 126 is AVAILABLE; 0 is FULL.
- CV service down and recorded timeline missing: demo lot is omitted, search still works.
- Private-parking search (`parkingKind === "private"`) must not show the demo lot.
- Opening a lot that has no `demo_counts` must render the card unchanged.

---

### Task 1: Backend threshold

**Files:**
- Modify: `services/public_lots_service/services/gate_counter.py:24` (`LIMITED_RATIO`)
- Test: `tests/public_lots_service/test_gate_events.py`

**Interfaces:**
- Produces: `status_for(occupied: int, capacity: int) -> LotStatus` now LIMITED when free <= 25% of capacity.

- [ ] **Step 1: Write failing test** `test_status_for_limited_at_25_percent_free` in the test file: `status_for(375, 500) == LotStatus.LIMITED`, `status_for(374, 500) == LotStatus.AVAILABLE`, `status_for(500, 500) == LotStatus.FULL`.
- [ ] **Step 2: Run** `pytest tests/public_lots_service/test_gate_events.py -v`; expect the new test to FAIL.
- [ ] **Step 3: Set `LIMITED_RATIO = 0.75`** and update its comment to "free share at or below 25%". Fix any existing assertion in that file that relied on 0.9.
- [ ] **Step 4: Run** the same command; expect all PASS.
- [ ] **Step 5: Commit** `feat(gate): limited at 25% free`.

### Task 2: Demo lot library

**Files:**
- Create: `frontend/src/lib/demoLot.ts`, `frontend/src/lib/demoLot.test.ts`
- Create: `frontend/src/lib/spotCounts.ts` (counts source)
- Modify: `frontend/src/types/index.ts` (`RecommendedLot`: add optional `demo_counts?: { free: number; total: number }`)

**Interfaces:**
- Produces in `demoLot.ts`:
  - `export const DEMO_LOT_ID = "demo-neighbourhood-lot"`
  - `export function statusFromCounts(free: number, total: number): "AVAILABLE" | "LIMITED" | "FULL"`
  - `export function freePercent(free: number, total: number): number`
  - `export function buildDemoRecommendedLot(counts: { free: number; total: number }): RecommendedLot` (sets `availability` and `current_occupancy` to `{ tier: statusFromCounts(..), source: "live", is_stale: false, freshness_minutes: 0, confidence: 1 }`, `demo_counts`, `arrival_prediction: null`, price `status: "unavailable"`, legs `status: "unavailable"`, `distance_m: 0`, a `ranking` with zero scores and empty arrays).
- Produces in `spotCounts.ts`: `export async function fetchSpotCounts(): Promise<{ free: number; total: number } | null>` (live `GET ${API.cv}/v1/cv/spots/lots` with `getToken()` bearer, first lot with non-null `free`; else recorded: fetch `/lot-demo/lot-demo.json`, pick the row for `(Date.now()/1000) % lastRowTime` from `[seconds, free, occupied]`; any failure returns `null`). Same logic as `ParkingSpotsPage.tsx`, which stays untouched.

- [ ] **Step 1: Failing tests** in `demoLot.test.ts`: `statusFromCounts(126,500)==="AVAILABLE"`, `(125,500)==="LIMITED"`, `(1,500)==="LIMITED"`, `(0,500)==="FULL"`; `freePercent(312,500)===62`; `statusFromCounts(0,0)==="FULL"`; `buildDemoRecommendedLot({free:100,total:500})` has `lot_id===DEMO_LOT_ID`, `lat 32.078`, `current_occupancy.tier==="LIMITED"`, `demo_counts` equal to input.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/lib/demoLot.test.ts`; expect FAIL.
- [ ] **Step 3: Implement** the three exports above plus the type field; implement `spotCounts.ts` with a test mocking `fetch` for: live success, live failure then recorded success, both failing returns `null`.
- [ ] **Step 4: Run** both test files; expect PASS.
- [ ] **Step 5: Commit** `feat(frontend): demo lot builder and count source`.

### Task 3: Search page and card integration

**Files:**
- Modify: `frontend/src/pages/SearchPage.tsx` (`markers` ~line 835, recommendations list ~line 1142, sort/compare untouched)
- Modify: `frontend/src/components/RecommendedLotCard.tsx` (below the `avail-rail`, ~line 116)
- Modify: `frontend/src/i18n/he.ts` (add `lot.demoCounts: (free, total, pct) => string` producing the Global Constraints text)
- Test: `frontend/src/components/RecommendedLotCard.test.tsx`, `frontend/src/pages/SearchPage.test.tsx`

**Interfaces:**
- Consumes: `fetchSpotCounts`, `buildDemoRecommendedLot`, `freePercent`, `DEMO_LOT_ID` from Task 2.

- [ ] **Step 1: Failing tests.** Card: a lot with `demo_counts {free:312,total:500}` renders text "312 פנויות מתוך 500 (62% פנוי)"; a lot without `demo_counts` renders no such text. SearchPage: after a lot search with `fetchSpotCounts` mocked to `{free:100,total:500}`, the demo lot name is in the list and a marker exists with kind `LIMITED`; with the mock returning `null` it is absent; with a private-parking search it is absent.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/RecommendedLotCard.test.tsx src/pages/SearchPage.test.tsx`; expect new tests FAIL.
- [ ] **Step 3: Implement.** In `SearchPage`, poll `fetchSpotCounts` every 2000 ms while mounted into state `demoCounts`; when `results.parkingKind !== "private"` and counts are non-null and `total > 0`, prepend `buildDemoRecommendedLot(demoCounts)` to the displayed recommendations and to `markers` (the existing marker mapper already derives `kind` from `current_occupancy.tier`). Keep it out of `compareIds`-independent logic by letting existing code treat it as a normal lot. Card shows the `he.lot.demoCounts` line when `lot.demo_counts` is set.
- [ ] **Step 4: Run** the two test files plus `cd frontend && npm test`; expect PASS.
- [ ] **Step 5: Manual check** with the dev server: search for lots, confirm the pin at Dizengoff Square has a status colour and the card shows the count line; take a screenshot for the owner.
- [ ] **Step 6: Commit** `feat(frontend): show Dizengoff demo lot in search`.
