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

If a forecast integration breaks the canonical site:
1. Disable forecast serving through the server-side mode or release gate.
2. Keep `availability_probability` null and return current occupancy evidence
   separately with its source and observation timestamp.
3. Revert only to a revision that preserves the nullable probability contract;
   never restore confidence-as-probability.
4. Preserve collected observations and verified tariff evidence. Do not reset
   the database or downgrade a migration that would destroy persisted data.
5. Keep production forecasts disabled until the cause is fixed and the exact
   rollback revision passes tests and review.

## 12. Codex Review and Data Revalidation — 2026-12-08

This dated addendum updates live refs and evidence without changing any
historical task ID or task description above. Development evidence and
canonical acceptance remain separate.

### Exact references

| Ref | Exact state | Meaning |
| --- | --- | --- |
| `origin/integration/canonical-5199` | `aca4863c31249ec1d15c0690ae97dde0ac08bb45` | Latest fetched remote canonical ref; includes local preview-proxy commit |
| Local `integration/canonical-5199` | `dcb4e9b92a45f93f3148c751e7643865561bdf4f` | One local docs-only commit ahead of fetched remote `aca4863c`; its worktree also has an uncommitted `SearchPage.tsx` change, preserved and not integrated |
| `claude/search-prediction-pricing` | `fa5584ce42a9c86b618005413da9ae00162fac5` | Existing development implementation; not canonical |
| Codex AS-OF code | `07121c7068812cccace4a416f4bac22140caf967` | Reviewed patch code; based on remote canonical `1dfc1c13` |
| Codex AS-OF docs | `13402a3322f4684c186462dd011f4affa8f705c4` | Review handoff and audit docs on that branch |
| Codex data audit | `ee3a6b22ad330d3330d421a644cd395682f6144f` | Read-only coverage audit branch based on local canonical `aca4863c` |
| Codex current handoff | `bbe09d4ace16f8b2cb0bc39ca404290f927229ff` | Data/source/migration/CI evidence docs on the same branch |
| PR #82 | `4bbc9aabad782604b15665cc78770bd0a7c12bde` | Open draft, base `codex/review-remediation`, GitHub API reports zero check runs |

Latest exact-head CI on canonical `aca4863c31249ec1d15c0690ae97dde0ac08bb45`
passed run `48003286345` (Frontend, Typecheck, Test, Lint, Frontend Search V2
E2E) and run `48003286363` (real Chromium autofill, Chromium journeys, and
real YOLO jobs passed; Anthropic evaluation skipped). These verify the
canonical base only; the AS-OF branch has no remote CI.

The AS-OF branch is not merged or pushed. Its code was locally tested, but a
separate Codex review pass returned **REQUEST_CHANGES**. That pass is supporting
evidence only and does not satisfy the repository's formal Claude/Codex
mutual-review requirement. Claude review and fresh CI remain pending.

### AS-OF review findings

1. **P1 — No enforcement at the data-preparation entry point.** The new
   `observations_known_as_of` helper rejects missing/naive timestamps,
   impossible fetch chronology, and rows fetched after the cutoff. It has no
   production/audit caller, so `validate_all` and `audit` can still consume rows
   without enforcing `fetched_at <= cutoff` (`pipeline.py`).
2. **P2 — Correction reconstruction loses valid history.** Tournament
   normalization drops every row for a lot/observation key when statuses
   conflict. This avoids choosing a leaked value but discards the value known
   before a later correction and the corrected value after it
   (`tournament.py`).
3. **P2 — Shadow matching has no correction lifecycle.** The matcher now
   rejects outcomes observed before prediction issuance, but it immediately
   attaches an eligible observation and has no fetch-time/version mechanism to
   revise that result after a provider correction (`shadow_ledger.py`).
4. **P2 — Full 90-day rebuild and unbounded snapshots remain.** GIS ingestion
   calls `refresh_real_stats` without `since`; incremental skip logic is not
   used on this path. Snapshot pruning exists as a helper but has no scheduled
   caller (`ingestion.py`, `forecast_training.py`).

The UTC-instant comparison, including the Asia/Jerusalem DST-fold case, the
cutoff helper's boundary checks, label split purge, boolean/non-finite score
rejection, and issue-time outcome predicate passed their focused regressions.
These isolated fixes do not close the findings above.

### Runtime, model, and shadow status

- Search V2 calls `predict_availability_batch` with a candidate lot, issue
  time, and candidate arrival. This proves a provider function is invoked; it
  does not prove a trained model is loaded or active.
- Canonical `PREDICTION_MODE` defaults to `disabled` and
  `PREDICTION_RELEASE_GATE_PASSED` defaults false. No trusted loader supplies
  the in-memory `validated_models` argument in the canonical runtime.
- Tournament training serializes a winner in memory to compute its checksum;
  no durable artifact write, model registry persistence, reload, or restart
  recovery was found in canonical code.
- Canonical `prediction.shadow_ledger` has SQL for
  `prediction.shadow_forecasts`, but the active DB has no such table and no
  runtime caller was found. The ledger feature flag is declared but unused.
- PR #82 contains a draft shadow-ledger migration on a non-canonical base. It
  has no checks and is not evidence that shadow persistence is integrated.
- Brier scoring includes both positive and negative availability outcomes.
  The Claude branch contains a Kish ESS implementation, but canonical serving
  returns null ESS and does not serve that calibrated estimator. No
  dependence-aware uncertainty or independent-day interval is available.
- The existing evaluator's ECE is a descriptive fixed-bin statistic, not
  calibration validation. Chronological splits exist, but calibration and
  production release evidence remain insufficient.

### Current read-only data snapshot

See [`prediction-data-quality-audit-2026-12-08.md`](../audits/prediction-data-quality-audit-2026-12-08.md)
for the complete method and limits. At `2026-12-08 06:29:06 UTC`, a repeatable-
read transaction found 37,418 live GIS rows, 35,486 unique lot/observation
keys, 1,932 extra duplicate rows, 145 lots, and no `fetched_at < observed_at`
rows. The interval contains six Jerusalem-local observation dates and four
weekday types; Friday through Sunday are absent. Valid lot-hour coverage is
55.4% over the six dates, below the 70% threshold and far below the 28-day
threshold.

The active database is at Alembic version `a4c2e1d8f907`; the prediction
context tables inspected were empty. Registry and shadow tables were absent.
No migration was applied. Existing evidence with 29,613, 28,955, and 105,844
raw rows uses different snapshots or duplicate keys; the approximately
94,000-versus-29,613 discrepancy remains unresolved.

Read-only migration review snapshot from 2026-12-08 (see the later check-run
refresh in section 13):

- PR #98 is draft at `e8fc14342477dca14cd3c193a15d3bc880ba55ee` and reports
  mergeability `UNKNOWN`. At that snapshot it had no check runs. It changes the existing
  `c91d2e3f4a5b` parent from `db032c178e4d` to `b8d7e4f90123` and adds the
  `a4c2e1d8f907` merge revision. The fetched canonical branch already has
  `c91 -> db032`, the same `a4c` merge revision, and an isolated PostgreSQL
  migration check previously reached single repository head `a8f1d3c6e902`.
  The PR patch therefore overlaps canonical migrations and rewrites ancestry;
  do not accept it without testing upgrade paths from databases recorded at
  the prior `c91` and `a4c` revisions.
- PR #82 is draft at `4bbc9aabad782604b15665cc78770bd0a7c12bde`, has no check
  runs, and is based on `codex/review-remediation`. Its shadow migration
  `c8d9e0f1a2b3` descends from `b8d7e4f90123`; `f4a6c8d0e2b4` merges it with
  `db032c178e4d`. This branch is not the current canonical migration graph and
  must be reconciled with that graph before review or application.
- The active database inventory has no `parking_tariffs`, model registry, or
  `prediction.shadow_forecasts` table. The prediction context tables exist but
  are empty. The source code check on a disposable PostgreSQL database is not
  evidence that any of these revisions were applied to the active database.

Do not create a competing migration branch or apply either draft migration to
the active database. First reconcile one additive migration path against the
actual deployed revision, then test each supported upgrade path in disposable
PostgreSQL and obtain exact-head CI plus independent review.

At inspection, a host `scripts.poll_gis` process existed and the database had
received a recent write. The GIS poller LaunchAgent was not loaded. This does
not establish continuous health, supervision, alerts, or restart recovery.
Do not count process presence as a passed poller-health or collection-recovery
acceptance criterion.

### Context provider status and scope

The active DB had zero rows in `prediction.data_sources`, `raw_records`,
`calendar_days`, `events`, and `ingestion_runs`. The Claude branch registers
calendar and event providers but does not collect/persist their data or connect
them to Search V2 inference. Repository `AGENTS.md` and `BACKLOG.md` prohibit
weather integration in this scope; leave weather unimplemented. Official-source
calendar, municipal-event, and road-closure collection still requires
source/version/license verification, persistence, freshness handling, and
inference-path evidence.

Read-only source verification on 2026-12-08 found these official candidates:

| Source | Verified metadata | Limits before implementation |
| --- | --- | --- |
| [Tel Aviv Open Data terms](https://opendatasource.tel-aviv.gov.il/en/Pages/FAQ.aspx) | Municipality says data may be shared/adapted for any purpose with appropriate credit; data is provided as-is and may change or be removed. Update cadence is defined per dataset metadata. | Verify each dataset's catalogue entry, attribution, cadence, and retention terms. General portal terms do not replace per-layer verification. |
| [IView2 ArcGIS service](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer) layer 410 (Digitel events) | Official service lists an event layer with `modified`, `publishdate`, `startdate`, `dateImport`, `title`, and `location` fields. | `iteminfo.licenseInfo`, `accessInformation`, and layer `copyrightText` are blank. Validate field timezone/meaning and dataset-level update cadence; do not infer event validity from presence alone. |
| IView2 layers 852/853 (roadwork and point roadwork) | Layer descriptions say they cover roadworks/events that affect traffic. Layer 852 carries start/end date and time as strings; 853 also provides typed combined start/end date fields. Both expose lane-reduction/closure wording fields. | Their `iteminfo.licenseInfo`, `accessInformation`, and `copyrightText` are blank. Layer 852's date/time strings and layer 853's timezone are undocumented in the inspected metadata. Confirm catalogue terms and timestamp semantics before normalizing or retaining. |
| [Civil Service Commission 2026 calendar](https://www.gov.il/BlobFolder/policy/calendar_2026/he/calendar_2026.pdf) | Official government circular published 2025-11-11 lists 2026 holidays, eves, shortened workdays, and multiple religious-community dates. | It is a dated civil-service work calendar, not a stable machine API or a direct parking-demand label. Verify each date/category and fetch the applicable annual version. |

The bounded ArcGIS metadata requests returned no feature records. No provider
was enabled, no context rows were collected, and none of these sources has
reached inference. Venue-site scraping and Waze layers were not selected; the
municipal terms explicitly distinguish third-party sites and third-party data.

### Legacy task status mapping

These are existing task IDs and descriptions; this addendum does not redefine
them. Development status does not imply canonical status.

| Existing IDs | Development evidence | Canonical status / remaining evidence |
| --- | --- | --- |
| 11, 129, 130, 133 | Temporal/data-quality audits and AS-OF branch changes exist; the AS-OF code review requests changes | Not accepted; cutoff not applied at the preparation entry point |
| 21, 22, 23, 24, 25, 132, 134, 139 | Baseline, registry, matching, Brier, ESS, gates, and in-memory artifact metadata exist on the Claude branch | Not canonical; no durable artifact or DB-backed registry/shadow execution |
| 29, 30 | Calendar/event source registration exists | No active collection, persistence, refresh, or inference join |
| 31 | Weather provider remains unintegrated | Kept out of scope under repository instructions |
| 32–43 | Research notes and partial feature helpers exist | No persisted context feeds or proven inference use |
| 135–137 | No completed persistent registry/shadow worker | Requires migration coordination, idempotent execution, outcome maturation, and restart tests |
| 138, 142 | Audit/process observations exist | Monitoring, supervision, gap alerts, and recovery are not proven |
| 143 | Weekend readiness was already red | Still red: zero Friday/Saturday/Sunday observations in the current snapshot |

The original NEXT-001–NEXT-060 ledger and existing task descriptions remain
unchanged. Current #59 status is authoritative for those NEXT IDs.

### Integration sequence and executable handoff

1. Remediate the four AS-OF findings above and add regression tests at the
   actual preparation, correction, and shadow-matching entry points.
2. Obtain Claude's review of the exact follow-up code commit; then run fresh
   CI on that exact SHA. Do not treat this Codex-side review as independent
   approval.
3. Resolve the open migration-graph work in PR #98 and the unrelated-base
   shadow work in PR #82 before creating a competing Alembic branch. Keep
   `prediction.shadow_forecasts` and model registry schemas additive; test from
   every supported deployed revision in disposable PostgreSQL databases.
4. Add artifact storage with checksum verification and dataset/evidence
   metadata, then prove model reload after process restart. No model payload or
   gate state may be accepted from user requests.
5. Add an idempotent shadow worker that loads eligible experimental artifacts,
   issues supported-horizon forecasts, stores immutable issue-time evidence,
   matches only mature outcomes known by fetch time, and persists evaluation
   metrics. Exercise an actual worker invocation and restart in an isolated
   runtime and database.
6. Keep calendar/events/road-closure collectors disabled until official source
   terms, timestamps, update cadence, persistence, and inference joins are
   verified. Do not add weather in this scope.
7. Continue GIS collection without fabricating gaps. Require 28 independent
   days, all weekdays, at least 70% valid hourly coverage, calibration and
   reliability evidence, independent review, and explicit owner activation
   before any production forecast can be enabled.

The canonical target has not received the AS-OF branch, a model artifact, a
shadow worker, or context collection through this handoff. No push, PR, merge,
deployment, active-database migration, historical data change, or production
forecast activation was performed.

## 13. Point-in-Time Remediation — 2026-12-08

This section records a follow-up implementation on a fresh worktree from the
verified canonical base. It does not supersede the pending independent review,
and it does not claim that prediction is active in the live serving path.

### Exact implementation scope

- Original base: `origin/integration/canonical-5199` at
  `aca4863c31249ec1d15c0690ae97dde0ac08bb45`; this branch has been rebased
  onto `origin/integration/canonical-5199` at
  `644ae37f6983203361b7e421b2dd4c8542c9f7e8` before publication.
- Branch/worktree: `codex/prediction-asof-remediation-20261208` /
  `/Users/alon/Desktop/just4park-prediction-asof-remediation-20261208`.
- Changed code: `pipeline.py`, `temporal.py`, `tournament.py`, and
  `public_lots_service/services/forecast_training.py`.
- Changed tests: prediction pipeline/tournament temporal tests and forecast
  training PostgreSQL tests.
- This is development evidence only. The work is not pushed, merged, deployed,
  migrated into the active database, or enabled for production serving.

### Changes and remaining limits

1. `observation_known_as_of` is the shared point-in-time predicate. It requires
   aware timestamps, `observed_at <= fetched_at <= cutoff`, compares UTC
   instants, and fails closed on missing/naive timestamps.
2. `pipeline.validate_all` uses that predicate, and `pipeline.audit` calls
   `validate_all`; late-fetched, future, missing-fetch and invalid chronology
   rows cannot contribute to audit coverage. Provider versions are selected
   by latest eligible fetch with stable tie handling; latest-time conflicts are
   counted in the audit.
3. `tournament.normalize` retains distinct fetched versions rather than
   discarding every status for a corrected observation. It accepts an explicit
   timezone-aware `as_of` cutoff, marks same-observation/same-fetch conflicts,
   and training example generation excludes unresolved conflicting versions.
   `run_experiment(as_of=...)` binds its dataset hash to the cutoff-filtered
   rows and rejects real-data experiments if `as_of` is omitted. Synthetic
   experiments may omit it.
4. The coarse GIS `LotStat` query now excludes future fetches and impossible
   fetch-before-observation rows. A PostgreSQL regression confirmed that a
   correction fetched one second after the cutoff does not overwrite the
   earlier version in the computed statistic.
5. The ingestion caller still invokes `refresh_real_stats` without `since`;
   therefore every poll may still hydrate/rebuild the 90-day window. Snapshot
   pruning remains an unused helper. No deletion or watermark was introduced.
6. `serving.py`, Search V2 runtime wiring, migrations, model artifacts/registry,
   and shadow-worker behavior were not changed. No active caller of
   `build_feature_vector` was found in the source tree; runtime prediction
   activation is not established by these tests.

### Verification on this branch

- `pytest tests/prediction_service -q`: 162 passed on the final prediction
  test tree, including real-data cutoff enforcement, multi-version correction
  cutoffs, and Jerusalem DST-fold handling.
- `pytest tests/public_lots_service -q` against isolated pgvector/PostgreSQL 16
  on tmpfs: 262 passed.
- Full backend command, run against the same production code before the last
  two prediction-only regression tests were added:
  `pytest -q -rs --ignore=tests/ai_service/test_golden_live.py -k 'not live_bedrock'`
  against that same disposable database: 896 passed, 2 skipped (optional
  Playwright and Ultralytics packages unavailable), 2 live Bedrock tests
  deselected by command; duration 668.85 seconds.
- `ruff format .`: passed (221 files unchanged).
- `ruff check .`: passed.
- `ruff format --check services tests alembic scripts lambda`: passed (220
  files).
- `mypy services`: passed with no issues in 120 source files after fixing
  two nullable timestamp narrowing errors found by the initial run.
- Repository Hebrew code-point scan: no matches; `git diff --check`: passed.
- No test container with persistent data was used; the dedicated
  PostgreSQL/pgvector test database was initialized on tmpfs and its container
  `j4p-asof-review-test-20261208` was stopped and removed after verification.
- Canonical Alembic metadata reports the single graph head
  `a8f1d3c6e902`; no migration was created or applied.

### Persistence design for the migration owner

This is a schema proposal, not an applied migration or an implemented registry.
Keep the existing production release gate closed and coordinate one additive
Alembic graph before coding persistence.

- Immutable model version record: model ID/version, artifact URI, SHA-256 of
  actual artifact bytes, dataset hash/version, training cutoff, feature schema
  version, training configuration, supported lot/horizon relations,
  calibration and evaluation evidence, lifecycle state, approving actor, and
  creation time. A checksum over metadata is not artifact integrity evidence.
- Immutable forecast issue record: model/version, lot ID, issue timestamp,
  target arrival, horizon, nullable probability, confidence and current
  occupancy as separate fields, model/feature versions, and provenance.
  Enforce idempotency over model version + lot + issue time + target + horizon.
- Correction-aware outcome/evaluation record: source observation identity,
  observed and fetched timestamps, outcome state, correction/version identity,
  evaluation revision, metrics version, and an idempotency key. Preserve prior
  evaluation evidence when a correction causes recalculation.
- No artifact storage backend, migration, worker scheduler, or persistent
  shadow configuration is selected or active. Reuse already-approved durable
  storage only; do not provision new paid resources. Test upgrades from every
  supported deployed revision in disposable PostgreSQL before application.
- A future shadow worker must default disabled, batch and horizon bounds must
  be explicit, and restart/retry must be idempotent. No such worker is wired
  into the current runtime.

### Refreshed branch and worktree inventory

- After the implementation worktree was created, remote canonical advanced
  from `aca4863c31249ec1d15c0690ae97dde0ac08bb45` through
  `dcb4e9b92a45f93f3148c751e7643865561bdf4f` to
  `644ae37f6983203361b7e421b2dd4c8542c9f7e8` (the latter resolves SearchPage
  ESLint ref-cleanup warnings). The local integration worktree now points at
  `644ae37f` and contains untracked marketplace execution/verification files;
  those were preserved and not inspected or modified. This branch is rebased
  on `644ae37f` before publication.
- A separate `worktree-claude+prediction-engine-audit` at `d8988f00917709692c1554fb7c930c8c63ef96fc`
  has uncommitted edits to `services/prediction_service/pipeline.py`,
  `tests/prediction_service/test_collector.py`, and the prediction foundation
  migration, plus unrelated formatting/documentation changes. It was read-only
  inspected and not modified. Its `pipeline.py` change overlaps the present
  patch by path and must be compared before any integration or cherry-pick.
- PR #82 is still an open draft at `4bbc9aabad782604b15665cc78770bd0a7c12bde`;
  the check-runs API returned `total_count: 0`. Its description's local test
  claims are not exact-head GitHub CI evidence.
- PR #98 remains an open draft at `e8fc14342477dca14cd3c193a15d3bc880ba55ee`.
  It has nine exact-head checks: eight succeeded and the Anthropic job was
  skipped. Those checks ran with base `f1355bac673d65fa254c0f246e773056c8f9fd77`,
  which is an ancestor of current remote canonical `aca4863c`; refresh checks
  after rebasing. The PR's actual diff changes
  `c91d2e3f4a5b_listing_draft_state.py` from `down_revision = db032c178e4d` to
  `b8d7e4f90123`; this is ancestry surgery on an existing migration, not a
  schema-free merge revision, regardless of its issue body summary.

### Integration status and next actions

Status: **REQUEST_CHANGES pending independent Claude review and exact-head CI**.
The follow-up closes the audit/preparation cutoff and correction-history
findings, but it does not close the shadow correction lifecycle, migrations,
durable model registry/artifact reload, executable persistent shadow worker,
incremental ingestion, retention policy, context collection, or data
eligibility blockers described above. Keep production mode disabled.

Before integration, rerun pinned type checking and all CI gates on the final
branch tip, then obtain the required independent review. Reconcile the single
Alembic graph before any registry or shadow schema work. A safe rollback must
disable serving and preserve nullable `availability_probability`; it must
never restore confidence-as-probability or delete historical observations.
