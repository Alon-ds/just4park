# Prediction V3 Checkpoint 04 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans for staged implementation. Tasks use checkbox syntax.

**Goal:** Produce reproducible, internal-only short-horizon experimental forecasts and context/research artifacts while preserving all production gates and the 600-second collector.

**Architecture:** Keep work in existing `services/prediction_service` modules and offline scripts. Use protected staged real-GIS data for research, apply point-in-time availability to every feature, and keep candidate model probabilities/artifacts separate from occupancy, serving, and persistent shadow tables. No migration, runtime restart, poller replacement, paid route call, merge, or deployment is in scope.

**Tech Stack:** Python, pandas, scikit-learn, existing prediction service, PostgreSQL only for existing isolated test database, pytest, Ruff.

**Spec:** User-provided JUST4PARK Prediction Engine V3.0 Checkpoint 04 attachment.

## Global Constraints

- Use only `/Users/alon/just4park` on branch `devloper`; do not create branches or worktrees.
- Do not overwrite local changes; worktree was clean at initial verification.
- Do not merge, deploy, force-push, or touch the historical runtime.
- Preserve 600-second GIS polling; never start a duplicate poller.
- Do not expose credentials, activate production prediction, or finalize weights.
- Do not use weather in model features, probabilities, or ranking.
- Leave probabilities null where data/model eligibility is not met.
- Database writes require exact connected-target validation; no migrations are planned.

## Review Focus

- Provenance must not be inferred from status, lot name, or shape: tests must fail closed on undeclared source lineage.
- Revisions fetched after forecast issuance must not affect features or target labels: add a future-known-at exclusion test.
- Missing and unknown event/closure fields must remain null and must not become zero/false.
- Experimental probability output must never be serialized as validated or reach production Search V2.
- Time-overlapping observations are dependent: report block counts and avoid unsupported confidence intervals.

## Files and Boundaries

- `services/prediction_service/tournament.py`: add missing baseline strategies without changing release gates.
- `scripts/`: reproducible provenance, persistence/decay, experiment and forecast artifact generation; all output paths are caller-supplied.
- `services/prediction_service/context.py`: point-in-time event/disruption features and simulation policy comparison, all research-only.
- `services/prediction_service/`: inspect existing model artifact/registry/shadow lifecycle and reuse only safe supported interfaces.
- `tests/prediction_service/` and `tests/`: regressions for provenance, AS-OF, persistence, baselines, context, and artifact separation.
- `docs/audits/`: corrected PRED-001–017 mapping and evidence report; preserve Checkpoint 03 unchanged.
- Protected staging outside Git: updated data manifest, event observation plan, transition results and forecast/report artifacts.

## Tasks

### Task 1: Reconcile branch state and restore the original register

- [ ] Read current local/remote heads and identify each unique commit without applying either side.
- [ ] Preserve both current `devloper` commits; do not merge/rebase without authorization.
- [ ] Add corrected PRED-001–017 definitions in Checkpoint 04 documentation, preserving Checkpoint 03 as historical evidence.
- [ ] Record any unresolved branch reconciliation requirement.

### Task 2: Validate source lineage and current lot identity

- [ ] Inspect export manifests, ingestion implementation, source metadata, backup provenance and provider identity keys.
- [ ] Add failing tests that reject `real_gis` classification when source lineage is missing/undeclared and preserve unknown rows without dropping source evidence.
- [ ] Implement only evidence-backed lineage assignments; leave unsupported 9,287 binary outcomes unverified.
- [ ] Query current public layer 970 and reconcile the 51 unmatched records by source code/status/history; leave unresolved IDs intact.
- [ ] Generate a source/lot eligibility report and update the protected dataset manifest reproducibly.

### Task 3: Verify collector and prepare safe upgrade/monitoring

- [ ] Read active root Compose/poller identity, source revision, database target, interval, health/log history, last writes and observation freshness.
- [ ] Inspect existing gap monitoring; add tests/monitoring only where the active collector path is clearly owned by this checkout.
- [ ] Prepare a stale-image rebuild/rollback procedure with image/config/data preservation and explicit health checks.
- [ ] Do not rebuild, restart, replace, or start another collector.

### Task 4: Build point-in-time context and prospective event plan

- [ ] Inspect event and disruption schemas and existing policy helpers.
- [ ] Add failing tests for late-retrieved context exclusion, cancellation/revision, exact spatial and temporal edges, unknown coverage and overlapping events.
- [ ] Implement missing typed context/feature schema and reproducible rolling 48-hour event retrieval only for sources with supported public data.
- [ ] Verify lot associations and preserve unknown ends/attendance/access data as null.
- [ ] Save pre-event analysis plan, treated/control lot assignments, six time windows and retrieval provenance in protected staging.

### Task 5: Measure comparable occupancy decay

- [ ] Add a reproducible analysis tool for common issue cohorts across all ten requested horizons.
- [ ] Report the four current/target conditional probabilities, confusion metrics, Brier, coverage, lots, independent local days and per-day performance.
- [ ] Use day-block resampling only if independent blocks justify it; otherwise report intervals as unavailable.
- [ ] Add per-lot/time slices only where sample thresholds are met; do not force monotonicity.

### Task 6: Complete baselines and tournament

- [ ] Add failing unit tests for always-available, global, per-lot, hourly/weekday, recency-weighted and hierarchical-smoothed estimators.
- [ ] Implement estimators in existing tournament interfaces and test fallbacks for unseen lots/time cells.
- [ ] Evaluate every candidate on the same eligible examples and chronological partitions; select on validation only and report holdout once.
- [ ] Add Brier skill, both class PR-AUCs, false availability/unavailability, class balance, coverage and lot metrics.
- [ ] Record tiny/imbalanced sample limitations and leave release gate unchanged.

### Task 7: Produce experimental forecast and owner scenario simulator

- [ ] Generate explicit `experimental_model_estimate`, `validated_forecast`, `unsupported`, and `missing` states in a research-only schema.
- [ ] Produce probabilities only at short horizons where training and live issue features are technically supported; longer horizons remain null.
- [ ] Generate a selected-lot report for at least ten lots where eligible, with data/freshness/event/closure overlays and honest missing curves.
- [ ] Add a deterministic policy simulator comparing baseline, context features and hypothetical event overrides; mark every override hypothetical and keep weather influence 0.
- [ ] Test that simulator output is never accepted by production serving/ranking contracts.

### Task 8: Verify registry/shadow lifecycle and ETA contract

- [ ] Inspect model serialization, persistence, shadow schema, outcome matching and Search V2 `arrival_at` contract.
- [ ] Add regression tests for checksum/schema/horizon binding, idempotent outcomes, late corrections, null versus zero and candidate-specific arrival.
- [ ] If DB-backed shadow storage needs a migration or runtime restart, stop before applying it and document the required approval; no migration is currently authorized.
- [ ] Preserve Hebrew status labels and never show experimental probability as verified availability.

### Task 9: Final regression and report

- [ ] Run the prior 236-test suite plus new focused tests against the validated isolated test DB.
- [ ] Run Ruff, format, applicable type checks and `git diff --check`.
- [ ] Write the corrected PRED register and evidence report with exact commit/runtime identities and remaining decisions.
- [ ] Update shared issue #59 with observed evidence; do not claim shared status rows as accepted or complete.

