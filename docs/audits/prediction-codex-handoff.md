# Prediction ML — Codex Integration Handoff

**Date:** 2026-12-07
**Branch:** `claude/search-prediction-pricing`
**Base:** `ad51713e` (previous 5 commits) + 3 new commits

## Prediction Serving Interface

The ML prediction component is in `services/prediction_service/baseline.py`.

```python
from services.prediction_service.baseline import (
    BaselineModel,
    prepare_observations,
    train_baseline,
    predict,
)

# Train
observations = prepare_observations(raw_tuples, cutoff=now)
model = train_baseline(observations, cutoff=now)

# Predict
result = predict(model, lot_id="tlv_76", arrival_at=future_time)
# result.availability_probability: float | None
# result.predicted_status: str
# result.confidence: float
# result.limitations: list[str]
```

## Forecast Contract Changes

`services/shared/schemas/forecast_contract.py` now includes:
- `confidence`: separate field (was incorrectly mapped to `availability_probability`)
- `availability_probability`: always `None` until calibrated model approved
- `serving_mode`: experimental | shadow | production | synthetic | unavailable
- `limitations`: list of strings explaining prediction quality
- `effective_sample_size`: weighted observation count
- Strict validators: probability [0,1], finite, timezone-aware timestamps

**Breaking change:** `availability_probability` on the forecast endpoint now returns
`null` instead of the previous confidence value. This is intentional — confidence
is NOT probability.

## Model Artifact Status

| Aspect | Status |
|--------|--------|
| Empirical baseline trained | Yes (from live DB data) |
| Calibrated probability model | No (insufficient data) |
| Model registry | Implemented (in-memory) |
| Shadow evaluation | Implemented (in-memory) |
| Production release gate | Exists, correctly blocks all current models |
| DB-backed model storage | Not yet (needs Alembic migration) |

## Supported Prediction Horizons

Currently the baseline model groups by (lot, weekday, hour). It supports any
horizon that maps to a known weekday/hour slot. However:

| Horizon | Support Level |
|---------|--------------|
| 15 min | Same as current hour slot |
| 30 min | Same as current hour slot |
| 1 hour | Maps to arrival hour |
| 2+ hours | Maps to arrival hour (no transition modeling) |
| Cross-day | Maps to arrival weekday/hour |

No sub-hour granularity. No transition probability between hours.

## Supported Parking Lots

54 lots have valid observations. See `docs/audits/prediction-lot-eligibility.csv`.
91 lots return `UNKNOWN` with `no_data_for_lot` limitation.

## Required Database Migrations

None yet. All new modules are stateless / in-memory. Future migrations needed for:
- Shadow prediction storage table
- Model registry persistence
- Context source ingestion tables (weather, events, closures)

**Coordinate with Codex before creating any new Alembic heads.**

## Configuration

| Setting | Current | Purpose |
|---------|---------|---------|
| `PUBLIC_LOT_FORECASTS_ENABLED` | env var | Enables forecast fallback in Search V2 |
| Release gate | Always closed | Blocks unvalidated forecasts from production ranking |

## Production Readiness Decision

**NOT PRODUCTION READY.** The data has:
- Only 5 observation days (need 28)
- Only 4 weekday types (need 7 — missing Fri/Sat/Sun)
- 34.5% hourly coverage (need 70%)
- No calibrated probability model
- No cross-validation (single source)

**Recommendation:** Continue shadow evaluation for 4+ weeks while data accumulates.
Re-evaluate after reaching 7-day weekday coverage and 28+ independent observation days.

## Files Changed (this branch)

### New files
- `services/prediction_service/baseline.py` — empirical baseline model
- `services/prediction_service/registry.py` — model lifecycle registry
- `services/prediction_service/shadow.py` — shadow evaluation store
- `tests/prediction_service/test_baseline.py` — 23 baseline tests
- `tests/prediction_service/test_registry.py` — 8 registry tests
- `tests/prediction_service/test_shadow.py` — 7 shadow tests
- `tests/public_lots_service/test_probability_separation.py` — 17 schema tests
- `tests/public_lots_service/test_temporal_integrity.py` — 14 temporal tests
- `docs/audits/prediction-data-quality-audit.md`
- `docs/audits/prediction-lot-eligibility.csv`
- `docs/audits/prediction-temporal-integrity.md`
- `docs/audits/context-provider-verification.md`
- `docs/audits/prediction-codex-handoff.md`

### Modified files
- `services/shared/schemas/forecast_contract.py` — P0: separate confidence from probability
- `services/public_lots_service/routes/lots.py` — P0: null probability, separate confidence
- `services/public_lots_service/services/forecast_training.py` — temporal upper bound fix

## Test Evidence

```
127 prediction tests passed (0 failures)
46 schema + temporal tests passed (0 failures)
mypy: 0 issues
ruff: 0 issues
```

## Remaining Blockers

1. Weekend parking data needed before any production activation
2. No DB-backed model persistence (in-memory only)
3. No context data collection running (calendar, events, weather all disabled)
4. No real-time shadow evaluation pipeline (store is in-memory)
5. Frontend `availability_probability` will now receive `null` — Codex should handle gracefully
