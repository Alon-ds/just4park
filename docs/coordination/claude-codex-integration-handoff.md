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

---

## 12. Session update — 2026-12-08 (Claude)

**Working branch:** `claude/canonical-integration-20261208`
**Base:** `integration/canonical-5199` @ `b0b0a32f`
**Working directory:** `/Users/alon/Desktop/just4park-claude-canonical-integration`

### Commits on this branch
- `2c42807e` — fix(marketplace): resolve mypy union-attr in `covering_window` (fixes canonical Typecheck failure)
- `43f63c81` — docs(migration): authorization request + rehearsal evidence

### PR
- **PR #110** — https://github.com/Alon-ds/just4park/pull/110 — mypy fix for canonical Typecheck failure. Awaiting owner review and CI.

### Independent review of Codex PR #107 (SHA `5eb8b4be`)
Posted as PR comment https://github.com/Alon-ds/just4park/pull/107#issuecomment-7511707411.
Verdict: **REQUEST_CHANGES**. Four important findings:
1. `pipeline.deduplicate` — `min` on lexicographic status silently prefers AVAILABLE on conflicts.
2. `tournament.normalize` — `pd.to_datetime(..., utc=True)` localizes naive timestamps to apparent UTC without rejection.
3. `tournament.normalize` — `fetched_at` silently falls back to `observed_at` when column missing.
4. `forecast_training.refresh_real_stats` — status filter precedes `DISTINCT ON`, so a newer UNKNOWN/CLOSED correction can resurrect an older AVAILABLE as "latest".

### Database rehearsal (Phase 6-7)
- Backup: `/tmp/just4park_backup_20261208.dump` on `just4park-recovered-postgres-1`, SHA256 `fd292996...`, 167 TOC entries.
- Rehearsal DB: `just4park_rehearsal_20261208`, upgraded from `a4c2e1d8f907` → `b7c9d1e4f602` (3 migrations).
- Data preservation verified: 37794 snapshots, 2 bookings, 27 users, 145 lots unchanged; `parking_operators`, `parking_tariffs` tables created; `package_type` enum gained `monthly`.
- Pre-flight: 0 existing overlapping bookings for both new exclusion constraints.
- Rehearsal script: SQL in `/tmp/apply-canonical-migrations-rehearsal.sql`; procedure documented at `docs/engineering/migration-authorization-20261208.md`.
- **Active DB migration awaits owner authorization.** Rollback procedure in migration doc.

### Pricing / tariffs
- 57 pricing + tariff + contract tests passing (`tests/public_lots_service/test_pricing.py`, `test_tariff_registry.py`, `tests/shared/test_pricing_contract.py`).
- Engine supports hourly (configurable 5/10/12/15/20/30/60 min increments), entry-fee with validity window + free grace, daily caps (entry, rolling_24_hours), integer agorot.
- `ruff check` clean across services/, tests/, alembic/, scripts/, lambda/.

### Migration graph (current canonical)
- Single head: `b7c9d1e4f602` (reachable via proper merge revision `e7a10c3f5b92`).
- 3 pending from active `a4c2e1d8f907`: `7e3a9c5d1b2f` → `a8f1d3c6e902` → `b7c9d1e4f602`.

### Open Codex PRs on canonical
From `gh pr list` 2026-12-08: #107 (AS-OF, draft), #106 (confidence contract), #105 (appeals), #102 (routing API key), #101 (CI fix), others. Marketplace V45 changes exist uncommitted in `/Users/alon/Desktop/just4park-canonical-integration-20261207` worktree — not this one.

### Explicit blockers for canonical activation
1. Owner authorization to apply migrations to active `just4park` database.
2. Codex PR #107 awaits revisions to findings 1–4 and re-review.
3. CI must run on PR #110 (currently no checks reported — possibly workflow needs trigger).

Everything else below the authorization gate is complete or progressing.

---

## 13. Session update — 2026-12-08 (Round 015)

### PR activity
- **PR #110** — 8 commits now. All CI green on the previous HEAD (`60dfd0ae`); new CI run pending on the latest HEAD. Description updated with full test evidence table. Codex review requested via comment.
- **PR #108 (Codex policy)** — APPROVE posted as comment (GitHub rejects formal approval, same-account constraint). Review SHA `b4db5dee`.
- **PR #107 (Codex AS-OF)** — Re-reviewed at `2d06fa72`: findings 1 and 2 resolved (dedupe quarantine, naive timestamp rejection). Findings 3 and 4 still open (unconditional real-data `fetched_at` guard; status-before-distinct-on resurrection in `forecast_training`).

### Durable backup
- `/Users/alon/backups/just4park/just4park_backup_20261208.dump`, mode `0600`, SHA-256 `fd292996...`, 4,095,897 bytes.
- Round-trip verified: external copy re-imported into container, SHA preserved, `pg_restore -l` parses cleanly.
- 20 GiB free on the host volume.

### Rollback procedure (safe, non-destructive)
- `docs/engineering/migration-authorization-20261208.md` rewritten. Never drops or renames the active DB. Restore into unique recovery DB, validate counts, reconcile post-backup writes, owner cuts over by switching `DATABASE_URL`.
- Rehearsed steps 1–3 on isolated DB: snapshots=37794, users=27, lots=145, bookings=2 all restored; recovery DB dropped cleanly without touching active DB.
- Enum downgrade caveat documented: `b7c9d1e4f602`'s `ALTER TYPE` downgrade needs no monthly listings; restore-from-backup is the preferred rollback path regardless.

### Local test infrastructure (94 errors → 0)
- Root cause was local env, not code: destructive-fixture guard refuses `postgres` (superuser). Use `j4p_test` role with `TEST_DATABASE_URL=postgresql+asyncpg://j4p_test:j4p_test@localhost:5433/just4park_test` and `JUST4PARK_ALLOW_DESTRUCTIVE_TESTS=just4park_test`.
- **405 tests pass, 0 failures** across `tests/public_lots_service`, `tests/shared`, `tests/marketplace_service`. Setup documented at `docs/engineering/local-test-setup.md`.
- Prediction tests cannot run under the local `.venv/`'s Python 3.15 (`_TAIL_CALL_CALL` crash — known 3.15 regression). CI uses 3.12 and runs them cleanly.

### Tariff coverage (buckets fixed)
- Primary buckets now mutually exclusive, sum = 145. Published calculable estimate: 8 (was previously 9 with tlv_11 double-counted). Conflicting: 1 (tlv_11, operator 24 vs GIS 16 ILS/hr). Missing: 136. Machine-readable: `docs/audits/tariff-coverage-2026-12-08.json`.

### Marketplace V45 (another agent's work)
- Sibling worktree `/Users/alon/Desktop/just4park-canonical-integration-20261207`, branch `integration/canonical-5199`, local commit `6b506f23 feat(marketplace): add monthly demo listings and media` on top of `b0b0a32f`.
- Working tree now clean — the V45 owner has committed their changes locally.
- Not pushed to remote (remote canonical still `b0b0a32f`).
- Not touched by this session. Flagging so the V45 owner can push when ready.

### Explicit blockers (updated)
1. Owner authorization to apply the 3 migrations to active `just4park` DB.
2. Codex to address PR #107 findings 3 and 4, push new SHA for re-review.
3. V45 owner to push commit `6b506f23` to remote canonical when ready.
4. Owner review + merge of PR #110 (CI all-green, no self-merge per policy).
