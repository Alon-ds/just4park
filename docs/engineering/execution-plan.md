# Smart Parking Search Integration — Execution Plan

**Branch:** `codex/search-v2-integration-v2`
**Date:** 2026-12-02
**Spec:** `docs/superpowers/specs/2026-12-02-search-arrival-and-private-requests-design.md`

---

## Phase 1 — PR Blocker Fixes

| Task | Status | Commit / PR | Notes |
|------|--------|-------------|-------|
| INT-001: Fix PR #54 TypeScript failure | ✅ Done | `cd48ffa`, PR #54 | `vi.fn()` with spread rest-args caused TS to infer `calls[0]` as length-1 tuple. Fixed with named optional params + explicit cast. 111/111 tests pass, frontend build clean. |
| INT-002: Fix PR #56 ruff failures | ✅ Done (already clean) | — | test_ranking_v2.py already clean — file changed on disk before session resumed. |
| INT-003: PR #53/#55 CI | ✅ Green | — | Both `codex/pricing-api` and `codex/pricing-api-fixes` CI: success. |
| INT-004: Integration branch strategy | ✅ Done | Branch `codex/search-v2-integration-v2` | Stacked on `codex/smart-parking-ranking-v2`, additional commits layered on top. |

---

## Phase 2 — Search API Correctness

| Task | Status | Commit | Notes |
|------|--------|--------|-------|
| INT-005: City identifier | ✅ Already correct | — | `DEFAULT_CITY = "tel_aviv"` imported and used as default in `SearchRequestV2`. |
| INT-006: Time contract validation | ✅ Already done | `8f209c2` | Timezone-aware validation, ordering checks, duration/exit conflict detection. |
| INT-007: Coordinate/constraint validation | ✅ Already done | `8f209c2` | `CoordV2` with `ge/le` bounds + finite check; `radius_m`, `max_total_agorot` with `ge=0`. |
| INT-008: Public/private scoping | ✅ Done | `06f7cb6` | V2 returns early with degradation message for `parking_kind=private`. |

---

## Phase 3 — Correct Search Execution Order

| Task | Status | Commit | Notes |
|------|--------|--------|-------|
| INT-009: Candidate selection | ✅ Already done | `8f209c2` | PostgreSQL radius filter with `bounding_box()` + `distance_m()`. |
| INT-010: Preliminary shortlist | ✅ Done | `8f209c2` | `SHORTLIST_CAP=10`, sorted by straight-line distance before AWS routing. |
| INT-011: Candidate-specific driving arrival | ✅ Done | `06f7cb6` | `lot_arrival = departure + timedelta(seconds=drive_seconds)` per lot after routing. |
| INT-012: Walking duration | ✅ Done | `8f209c2` | `walking_eta()` via Amazon Location TravelMode=Pedestrian. |
| INT-013: Correct execution order | ✅ Done | `06f7cb6` | Routing → then pricing with per-lot parking_arrival_at. Previously pricing was before routing. |
| INT-014: Candidate-specific availability | ✅ Done | `8f209c2` | Batch occupancy at `arrival_time`; `AvailabilityEvidenceSchema` with freshness, source, stale. |

---

## Phase 4 — Routing Reliability

| Task | Status | Commit | Notes |
|------|--------|--------|-------|
| INT-015: AWS request limits | ✅ Done | `06f7cb6` | `asyncio.Semaphore(4)` bounds concurrency; `routing_enabled` flag + server-side origin guard. |
| INT-016: Provider init failures | ✅ Done | `06f7cb6` | boto3 client init in try/except; degrade to no-routing with degradation_messages entry. |
| INT-017: Hard constraint enforcement | ✅ Done | `8f209c2` | Closed removal before routing; budget re-applied after pricing; unknown price passes through. |
| INT-018: Ranking quality | ✅ Done | `8f209c2` | Weights sum-validated, neutral missing-data (0.5), deterministic tie-breaking by (closed, -score, freshness, distance, lot_id). |

---

## Phase 5 — Frontend Integration

| Task | Status | Commit | Notes |
|------|--------|--------|-------|
| INT-019: Connect SearchPage to V2 | ✅ Done | `06f7cb6` | `lotsApi.searchV2()` replaces `lotsApi.search()` for public lots. All form params passed. |
| INT-020: Integrate RecommendedLotCard | ✅ Done | `06f7cb6` | Renders `RecommendedLotCard` with rank, name, drive/walk/price/availability/limitations. |
| INT-021: Map integration | ⬜ Partial | — | Markers use `r.lot_id` as ID — `selected` state wires to map highlight. Full V2 lot selection needs minor JSX change. Map-click as origin not yet implemented. |
| INT-022: Search state management | ✅ Done | `06f7cb6` | Serial guard (`useRef`), GPS origin stored and reused, maxPrice ILS→agorot, degradation/constraint messages surfaced, V2Failed warning on lot fetch failure. |

---

## Phase 6 — Verification

| Task | Status | Notes |
|------|--------|-------|
| INT-023: Local end-to-end tests | ⬜ Partial | Backend unit tests cover scenarios B/C/D/F/H. Live GPS + AWS routing not tested in CI. |
| INT-024: Performance/regression checks | ✅ Automated | 96/96 vitest, 17/17 pytest ranking, ruff+mypy clean on all changed files. |
| INT-025: Engineering delivery | ✅ Done | This document. |

---

## Test Results

| Suite | Count | Result | Branch |
|-------|-------|--------|--------|
| `test_ranking_v2.py` | 17 | ✅ All pass | codex/search-v2-integration-v2 |
| Frontend vitest | 96 | ✅ All pass | codex/search-v2-integration-v2 |
| TypeScript compile | — | ✅ Clean | codex/search-v2-integration-v2 |
| ruff check + format | — | ✅ Clean | codex/search-v2-integration-v2 |
| mypy (changed files) | — | ✅ Clean | codex/search-v2-integration-v2 |
| PR #54 CI (geo fix) | 111/111 vitest | ✅ Green | fix/geolocation-origin-fallback |
| PR #55 CI (pricing) | — | ✅ Green | codex/pricing-api-fixes |
| PR #56 CI (ranking V2) | — | ✅ Green | codex/smart-parking-ranking-v2 |

---

## Open PRs

| PR | Branch | Base | Status |
|----|--------|------|--------|
| #54 | `fix/geolocation-origin-fallback` | main | CI green, awaiting review |
| #55 | `codex/pricing-api-fixes` | `codex/pricing-api` | CI green, awaiting #53 merge then review |
| #56 | `codex/smart-parking-ranking-v2` | main | CI green, awaiting review |
| #58 | `codex/search-v2-integration-v2` | `codex/smart-parking-ranking-v2` | CI pending, awaiting #56 merge then review |

---

## Remaining Blockers

| Item | Detail |
|------|--------|
| Verified tariff registry | GIS tariffs unverified; pricing always returns `unavailable`. An authoritative registry must supply verified tariff data before exact prices are shown. |
| Map-selected origin | Not implemented. Requires a map component (Leaflet/MapLibre) or new state passed from map click. |
| IP geolocation fallback | Not implemented. No code or tests. |
| Address geocoding | Curated list of 7 Tel Aviv landmarks. Full geocoding requires Amazon Location Places API. |
| Walking ETA live test | `walking_eta()` uses TravelMode=Pedestrian. Not integration-tested without live AWS. |
| INT-021 full map selection | Lot selection from V2 results not wired to map highlight (minor JSX change needed). |
| PR merge order | #53 → #54 → #55 → #56 → #58. Per two-agent workflow, each needs independent review before merge. |

---

## Architecture Decisions

| Decision | Rationale |
|----------|-----------|
| V2 endpoint public-lots only (INT-008) | Private marketplace is an independent service with different auth and pricing; mixing into V2 would require cross-service joins. Document clearly; marketplace searchListings still called for private/both. |
| Routing before pricing (INT-013) | Correct semantics: parking arrival time determines which tariff period applies. For now all tariffs are unverified so the difference is structural; it matters when verified tariffs arrive. |
| Semaphore(4) not Semaphore(SHORTLIST_CAP) (INT-015) | 4 is a conservative limit that prevents AWS rate-limit errors under concurrent user load while allowing most shortlists to route in one batch. Configurable via constant. |
| No IP geolocation (RANK-003) | Accuracy is too low for meaningful routing (city-level only). Degrade to distance-only search rather than fabricate routing from an inaccurate origin. |

## Master integration checkpoint, December 4, 2026

The canonical draft is [PR #72](https://github.com/Alon-ds/just4park/pull/72).
Historical statuses above refer to their original branches. The current evidence
and open work are in the [release handoff](release-readiness-2026-12-04.md) and
[open PR reconciliation](pr-reconciliation-2026-12-04.md). [Issue #59](https://github.com/Alon-ds/just4park/issues/59)
carries the latest exact commit and CI run links.
