# Parking Prediction V1.1 and Availability-First Ranking Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Correct six V1 evidence and freshness defects, make positive horizons future-only, rank reliable availability evidence first, and produce a separate reproducible V1.1 research artifact and matched comparison without enabling production predictions.

**Architecture:** Preserve the V1.0 artifact and the existing experimental/production boundary. Add conservative AS-OF de-duplication and dependence diagnostics to the prediction data contract; require valid current observation metadata and transitions. Keep zero-horizon occupancy informational while future horizons use supported empirical history or abstain. Apply availability evidence tiers before existing composite ranking weights, then present current status and arrival forecast separately. Produce a separately versioned research artifact and matched 48-hour comparison in existing S3 shadow storage only if provenance and reproducibility gates are met.

**Tech Stack:** Python 3.12, pytest, FastAPI/Pydantic, React/TypeScript/Vitest, Playwright, AWS MCP/S3, existing V1 artifact and consolidated observation schema.

**Spec:** `/Users/alon/.codex/attachments/56433dd1-cfcd-4bd8-978e-4f388e71247f/Pasted text.txt`; evidence: `docs/audits/prediction-v1-checkpoint-12a-2026-12-11.md`, `docs/audits/prediction-v1-checkpoint-12b-2026-12-11.md`.

## Preflight and decisions

- Verify root/branch/HEAD/status; never touch unrelated Appeals, configuration, password, or temporary files currently changed/deleted in the shared working tree.
- Verify active Compose project/container/source revision/port and isolated database identity. Do not restart the stack.
- Inspect current v1 tests, service/API schemas, ranking candidate shortlisting, and UI. Read 12B tests and audit before adaptation.
- Resolve latest approved S3 sources from manifest and read historical artifacts only into AWS MCP memory. No permanent local historical data. No Athena or paid infrastructure unless a configured read-only path is already valid.
- Ruling: if newer independently verified real parking observations are absent, V1.1 must state that it uses no newer verified training data and must not inflate evidence from the 4-day corpus; holdout comparisons remain exploratory.
- Ruling: no production release gate, model registry artifact, or experimental ranking flag is changed. V1.1 is research-only and stored under a new content-addressed S3 key.

### Execution ledger

- Preflight: branch `devloper`, HEAD `d03d2193e4c60982f39b3a3e51d7e1da8c5b7944`. Working tree already contains Appeals/config changes and deletions; leave them untouched.
- Runtime: root Compose project `just4park`; active web port 5199 is correct. Frontend image label revision `ed403fe-dirty` differs from checkout; backend source label is `unknown`. No runtime restarts planned. Isolated test DB config exists (`just4park_test`, `j4p_test_runner`, localhost:5433); password redacted.
- Confirmed causes from 12B tests and code: `predict_v1` rounded all sub-five-minute values into the zero/current branch; freshness omitted `observed_at` and future check; history counted duplicate identities and set ESS=n; `PredictionRequest.current_is_stale` was not forwarded into V1; transitions accepted malformed observation pairs; `ranking_v2.rank` sorted only composite score while route shortlisting selected by distance before ranking.
- `docs/audits/prediction-v1-checkpoint-12b-defect-tests.py` is the reproducible RED source for six defects. Do not edit user-owned existing source/tests outside the scoped paths above.

## Files and responsibilities

- `services/prediction_service/v1.py`: input validity, deterministic deduplication, dependence/ESS representation, future-horizon estimate/abstention semantics, and transition evidence gating.
- `tests/prediction_service/test_v1.py`: regressions for the six 12B defects, exact horizon edge behavior, state/freshness combinations, duplicate invariance, dependence-identifiability, and AS-OF rules.
- `services/public_lots_service/services/ranking_v2.py` and `tests/public_lots_service/test_ranking_v2.py`: availability tier comparator before preserving within-tier scores.
- Search V2 candidate selection in `services/public_lots_service/routes/lots.py` and relevant service tests: preserve unknown alternatives and avoid pre-ranking truncation that excludes supported available options.
- `frontend/src/components/RecommendedLotCard.tsx`, `frontend/src/pages/SearchPage.tsx`, locale/type files and component tests: separate current occupancy and arrival forecast, clear Hebrew labels, warning/diagnostics disclosure, zero/null behavior.
- `scripts/` plus `tests/scripts/`: deterministic, AS-OF-reproducible V1.1 research artifact and matched 48-hour comparison builder; artifact schema contains source fingerprint/cutoff/config/policies/evaluation/SHA, with no V1.0 overwrite.
- `docs/audits/prediction-v1-checkpoint-12c-2026-12-11.md`: evidence, test results, runtime/API/screenshot links, artifact keys and blockers.

## Tasks

### 1. Reproduce and fix V1 data validity defects (TDD)

- [ ] Port/adapt each 12B failing case into canonical prediction tests; run to confirm expected failures.
- [ ] Add deterministic canonical identity handling for duplicate observations, retaining correction provenance and rejecting conflicting same-identity records rather than silently counting both.
- [ ] Require timestamp order and non-null `observed_at`/`fetched_at`; reject future observations relative to fetch and issue.
- [ ] Replace raw `n` with explicitly identifiable temporal dependence estimation (not distinct-day count); constant or degenerate series report ESS as unidentified and do not count raw rows as independent evidence. Preserve rows as descriptive `sample_count`.
- [ ] Gate transitions on current stale flag, trustworthy observation timestamp/age, valid source, valid status, and AS-OF transition pairs.
- [ ] Run focused tests RED→GREEN and prediction service suite.

### 2. Remove immediate/future horizon ambiguity (TDD)

- [ ] Test exact zero, `0 < h < 5`, `h=5`, 4.99, 5.00, 5.01, 9.99, 10.00, and 15-minute horizons.
- [ ] Keep exact zero current occupancy informational; positive horizons use only future-target evidence or return NULL. Never emit deterministic future probability solely from current status.
- [ ] Compare supported persistence and historical approaches chronologically; keep bucket resolution honest and record insufficient sub-10-minute empirical precision.
- [ ] Verify source/API schemas retain current evidence even when future prediction abstains.

### 3. Availability-first backend ranking (TDD)

- [ ] Add tests that validated favorable forecasts and supported fresh AVAILABLE current evidence outrank unknown evidence within horizon/hard constraints.
- [ ] Add test that validated unfavorable arrival forecast is not rescued by current availability.
- [ ] Preserve secondary composite weights within evidence tiers; keep unknown candidates visible when no stronger options exist.
- [ ] Trace candidate generation/shortlisting/top-three ordering and adjust only prediction/ranking-scope code.
- [ ] Run ranking and Search V2 suites.

### 4. Frontend evidence and forecast language (TDD)

- [ ] Add component tests for `אין מספיק נתונים לחיזוי`, `פנוי כרגע`, `זמינות לא ידועה`, research-only warning, expandable diagnostics, and numeric zero vs NULL.
- [ ] Keep current and arrival evidence in distinct sections; hide raw diagnostics/model detail in disclosure.
- [ ] Verify visible sort and ETA fields agree with server-ranked evidence and candidate timing.
- [ ] Run focused tests, full frontend suite, build, and actual local Playwright Search V2 flow.

### 5. V1.1 research artifact and matched comparison

- [ ] Read source inventory and manifest via AWS MCP; prove hash, provenance, unique identities, training eligibility, cutoff/date/weekend coverage. If evidence is not newer and independently verified, encode that limitation and do not claim improved accuracy.
- [ ] Implement deterministic artifact generation with immutable V1.0.0; include exact source key/version/digest, code/config version, cutoff, evidence policy, dependence method, chronological split and results.
- [ ] Build 48-hour, 10-minute grids for V1.0 and V1.1 with same 54-lot universe, issue time, and AS-OF cutoff. Exclude current-only points from future coverage and all proper scores. Score only matched held-out outcomes; stratify by lot and horizon; report nulls where no match/support exists.
- [ ] Store CSV/Parquet/manifest in existing S3 shadow research prefix using content-addressed keys; verify readback SHA/row counts. Never overwrite old artifacts or download historical sources to local disk.
- [ ] If newer independent evidence or valid future holdout does not exist, report the artifact/comparison as incomplete rather than fabricate training or accuracy gains.

### 6. Integration, review, and final verification

- [ ] Confirm explicit test database is isolated and safe; do not use destructive bypasses outside that target.
- [ ] Run all relevant prediction, ranking, Search V2, frontend regression suites, and Playwright against `http://127.0.0.1:5199/`; record and classify all pre-existing failures without touching Appeals/unrelated features.
- [ ] Capture API and screenshot evidence for Bograshov, Tel Nordau, Sapir from the active local website.
- [ ] Keep prediction production gate closed; verify V1.0.0 hash unchanged and no other working-tree changes overwritten.
- [ ] Request a fresh code review, fix any Critical/Important findings with RED→GREEN tests, then run verification again.
- [ ] Complete `docs/audits/prediction-v1-checkpoint-12c-2026-12-11.md` with actual outputs, artifact integrity, GREEN/RED/EMPTY matrix and explicit remaining gaps.

