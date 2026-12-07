# Phase 0 — Baseline Architecture Audit

**Branch:** `claude/search-prediction-pricing`  
**Base SHA:** `80785990`  
**Date:** 2026-12-07

## 1. Prediction System

### What exists

| Component | File | Purpose | Status |
|-----------|------|---------|--------|
| `occupancy_provider.py` | `services/public_lots_service/services/` | Batch occupancy: live snapshots → `LotStat` forecast fallback | **Active in Search V2** |
| `forecast_training.py` | `services/public_lots_service/services/` | Rebuilds `LotStat` weekday/hour bins from 90-day live snapshots | **Active, called by ingest** |
| `context_forecast.py` | `services/public_lots_service/services/` | Experimental Bayesian demand estimation | **Dead code — not called** |
| `prediction_service/pipeline.py` | `services/prediction_service/` | Data quality tooling (dedup, validate, audit) | **Dead code — no model** |
| `forecast-contract.ts` | `frontend/src/lib/` | `ForecastResult` TypeScript interface | **Dead code — never imported** |

### Key findings

1. **No prediction model exists.** `prediction_service/` is data preparation tooling only. The only "forecast" is `LotStat` weekday/hour averages.
2. **Search V2 deliberately gates forecast data.** Line 276 of `lots.py`: `status=reading.status if reading.source == "live" else LotStatus.UNKNOWN` — all non-live readings become UNKNOWN for production safety.
3. **`context_forecast.py` is experimental and not live.** Its `DemandEstimate.demand_index` is explicitly "NOT a calibrated probability."
4. **Forecast confidence is hardcoded at 0.6** in `occupancy_provider.py`, not derived from data quality.
5. **`FORECAST_AFTER` threshold is 30 minutes** — arrival times >30min out skip live snapshots entirely.

## 2. Search V2 Pipeline

**File:** `services/public_lots_service/routes/lots.py` (464 lines)

Flow: spatial candidates → batch occupancy → hard constraints → shortlist(10) → AWS routing → pricing → ranking → top 3

### Architecture

- Spatial: loads all lots, Python-side distance calculation (scales at 94 lots)
- Occupancy: `get_occupancies()` batch query with `DISTINCT ON`
- Hard constraints: closed lots excluded; budget filter is fail-closed
- Shortlist: top 10 by distance after hard constraints
- Routing: AWS Location Routes V2 (drive + walk times)
- Pricing: `calculate_price()` from `tariff_registry` → `pricing.py`
- Ranking: `ranking_v2.py` weighted scoring (availability 0.30, price 0.25, drive 0.20, walk 0.15, distance 0.10)

## 3. Pricing System

### Tariff registry: empty

`tariff_registry.py` `_INDEX = {}` — no verified tariffs. `resolve_tariff()` always returns `Tariff(hourly_agorot=None)` → `pricing.py` returns `status="unavailable"`.

### Pricing engine: conservative, correct

`pricing.py` `calculate_price()`: fail-closed (unverified = unavailable), integer agorot, hourly billing, daily max with entry/rolling_24_hours cap policies. The engine works — it just has no data to work with.

## 4. Ranking System

`ranking_v2.py` v2.0.0-experimental: weighted scoring, `MISSING_SCORE=0.5` for unknown values. With empty tariffs, every lot gets `price_score=0.5` (neutral). Forecast readings get `FORECAST_CONFIDENCE_FACTOR=0.8` discount, but the Search V2 gate converts them to UNKNOWN first, so this factor never applies in practice.

## 5. Database State

- PostgreSQL on port 5433 (local)
- Test DB has no tables (empty, auth issues for DB-dependent tests)
- `occupancy_snapshots` table grows unbounded (no retention — known watch item #1)
- `lot_stats` table: weekday/hour bins, rebuilt fully on each ingest cycle

## 6. Frontend

- `ForecastResult` interface defined in `forecast-contract.ts` but never imported
- No forecast display, no prediction UI, no pricing comparison view

## 7. Test Baseline

- **Backend:** 147 passed, 87 DB-dependent errors (pre-existing auth issue), 11 public_lots unit tests pass
- **Frontend:** blocked — npm `allowScripts` prevents esbuild postinstall, vitest hangs. Run `npm install-scripts approve esbuild` then `npx vitest run` to verify.

## 8. Critical Gaps for Integration

1. **No prediction model** — `LotStat` bins are the only forecast, and Search V2 discards them
2. **Empty tariff registry** — pricing always returns "unavailable"
3. **Frontend contract unused** — `ForecastResult` is dead code
4. **No future-time search** — arrival time parameter exists but forecast gate blocks it
5. **No comparison view** — frontend shows list only

## 9. Recommendations for Phase 1+

1. **Phase 1:** Audit why `LotStat` forecasts are gated to UNKNOWN — determine if this is a quality issue or conservative default. If quality is sufficient, consider enabling with appropriate confidence discounts.
2. **Phase 2:** Implement actual prediction (the `LotStat` bins are coarse weekday/hour averages — a real model could use trend, seasonality, special events).
3. **Phase 7:** Tariff architecture — build verified tariff collection pipeline before enabling pricing.
4. **Phase 10:** Frontend redesign — wire `ForecastResult` contract, build comparison view.
