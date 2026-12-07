# Claude–Codex Integration Handoff

**Date:** 2026-12-07
**Author:** Claude (ML/Prediction owner)

## 1. Branch Status

| Branch | HEAD | Verified |
|--------|------|----------|
| `integration/canonical-5199` (local) | `d29ac03a` | Yes |
| `integration/canonical-5199` (remote) | `0459f37c` | Yes — local has 3 extra commits |
| `claude/search-prediction-pricing` | `a57e2578` | Yes — 10 commits on branch |
| `codex/prediction-search-integration` | `b2cc7cc4` | Read-only inspected |
| `codex/pricing-release-validation` | `562b9c72` | Read-only inspected |

## 2. Completed Work (Claude)

### P0 Fixes
- **Confidence ≠ Probability:** `availability_probability` now returns null; `confidence` is a separate field
- **Temporal upper bound:** `observed_at <= now` prevents future leakage in training
- **Brier score:** Now includes FULL outcomes (was excluding negative cases)
- **Kish ESS:** Proper `sum(w)^2/sum(w^2)` replaces plain `sum(weights)`
- **Registry gates:** Production promotion requires 28+ days, 7 weekdays, 70% coverage, calibration, review

### Statistical Baseline
- Empirical P(available | lot, weekday, hour) with recency weighting
- Hierarchical smoothing for sparse slots
- Proper status mapping (AVAILABLE/LIMITED = positive, FULL = negative)

### Infrastructure
- Model registry with lifecycle enforcement
- Shadow evaluation store with Brier score
- 187 passing tests (no prediction failures)

### Audit
- Historical data quality audit: 29,613 records, 5 days, 145 lots
- 54 lots with valid observations, 91 permanently UNKNOWN
- 81-hour collection gap (Dec 3-6) — poller was down
- Lot count increased from 94 to 145 on Dec 7 (GIS expansion)

## 3. Forecast Contract (Shared)

The `ForecastResultSchema` in `services/shared/schemas/forecast_contract.py` now has:

```python
class ForecastResultSchema(BaseModel):
    lot_id: str
    arrival_at: datetime          # timezone-aware required
    issued_at: datetime           # timezone-aware required
    predicted_status: PredictedStatus
    availability_probability: float | None = None  # [0,1] or null; NEVER confidence
    prediction_interval: tuple[float, float] | None = None
    confidence: float | None = None  # separate from probability
    reliability: ForecastReliability
    model_version: str
    evidence_volume: int
    effective_sample_size: int | None = None
    contributing_factors: list[str]
    limitations: list[str] = []
    serving_mode: ServingMode = ServingMode.unavailable
```

**Breaking:** `availability_probability` now returns `null` from the forecast endpoint.

**Codex action:** Frontend must handle null probability gracefully. Do NOT fall back to confidence.

## 4. Codex Serving Module Compatibility

Codex's `services/prediction_service/serving.py` is well-designed:
- `PredictionMode` with disabled/synthetic_demo/shadow/validated_real
- Proper fail-closed behavior
- Does NOT restore confidence-as-probability bug
- Compatible architecture — Claude's baseline model can be wired as a `validated_models` predictor

**No conflict.** Codex's serving module and Claude's baseline model are complementary.

## 5. Files to Integrate

### Claude files to merge (safe, no conflicts with Codex):
- `services/prediction_service/baseline.py` — NEW
- `services/prediction_service/registry.py` — NEW
- `services/prediction_service/shadow.py` — NEW
- `services/shared/schemas/forecast_contract.py` — MODIFIED (adds fields, validators)
- `services/public_lots_service/routes/lots.py` — MODIFIED (forecast endpoint fix)
- `services/public_lots_service/services/forecast_training.py` — MODIFIED (temporal bound)
- All `tests/prediction_service/test_baseline.py`, `test_registry.py`, `test_shadow.py` — NEW
- All `tests/public_lots_service/test_probability_separation.py`, `test_temporal_integrity.py` — NEW
- All `docs/audits/*` and `docs/coordination/*` — NEW

### Potential overlaps:
- `services/prediction_service/validation.py` — both branches modify; Claude adds temporal checks, Codex extends gate metrics. Manual merge needed.
- `services/public_lots_service/routes/lots.py` — both branches modify the forecast endpoint. Codex adds candidate-specific serving; Claude fixes probability semantics. Manual merge needed.

### Codex files NOT to overwrite:
- `services/prediction_service/serving.py` — Codex owns
- `services/prediction_service/forecast.py` — Codex owns
- `services/prediction_service/tournament.py` — Codex owns
- `services/prediction_service/evaluation.py` — Codex owns
- All frontend files — Codex owns

## 6. Database Migrations

**Claude:** No new Alembic migrations created. All new modules are stateless.
**Codex:** Check `codex/pricing-release-validation` for tariff persistence migrations.

No conflicting migration heads introduced by Claude's work.

## 7. Configuration

| Setting | Value | Notes |
|---------|-------|-------|
| `PUBLIC_LOT_FORECASTS_ENABLED` | env var | Forecast fallback in search |
| `PREDICTION_MODE` | Codex's serving config | disabled/synthetic_demo/shadow/validated_real |
| `PREDICTION_RELEASE_GATE_PASSED` | Codex's config | Must remain False |
| `ENV` | production default | Required for safety |

## 8. Production Readiness

**NOT PRODUCTION READY.**

| Requirement | Status | Gap |
|------------|--------|-----|
| 28+ independent observation days | 5 days | 23 days |
| 7 weekday types | 4 | Missing Fri/Sat/Sun |
| 70%+ hourly coverage | 34.5% | 35.5% gap |
| Calibrated probability model | No | Needs sufficient data |
| Independent review | No | Pending |
| Weekend data | None | Critical gap |

**Recommendation:** Continue shadow evaluation for 4+ weeks minimum. Re-evaluate when weekend data exists.

## 9. Remaining Blockers

1. Weekend data collection (critical — poller must run Fri/Sat/Sun)
2. DB-backed model persistence (in-memory registry is not durable)
3. Context providers disabled (calendar, events, weather)
4. Codex frontend must handle null `availability_probability`
5. Shared `validation.py` needs manual merge

## 10. Recommended Integration Order

1. Merge Claude's P0 fixes first (contract changes)
2. Merge Claude's baseline + registry + shadow modules
3. Merge Codex's prediction serving + search integration
4. Manual merge of `validation.py` and `lots.py` overlaps
5. Run full regression suite
6. Independent review of merged result

## 11. Rollback Plan

If integration breaks the canonical site:
1. `git revert` the merge commit on `integration/canonical-5199`
2. Forecast endpoint returns to pre-fix behavior (confidence-as-probability)
3. This is acceptable short-term but the P0 must be re-applied
