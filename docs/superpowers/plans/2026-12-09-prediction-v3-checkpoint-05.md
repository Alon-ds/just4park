# Prediction V3 Checkpoint 05 Implementation Plan

> **For agentic workers:** Use this plan task by task. Steps are test-first and tracked inline.

**Goal:** Establish an isolated, durable, research-only shadow forecast lifecycle that is idempotent by 600-second collection cycle and evaluates only matured real observations.

**Architecture:** Preserve the existing GIS pull endpoint and prediction modules. Add collection-cycle/sample identity and minimal prediction registry, immutable shadow forecast and versioned evaluation tables in a child Alembic migration; validate schema and lifecycle in a disposable PostgreSQL target only. Keep the active collector and production prediction gates unchanged.

**Tech Stack:** Python, FastAPI, SQLAlchemy async, Alembic, PostgreSQL, pandas/scikit-learn, pytest, Ruff.

**Spec:** User Checkpoint 05, supplied attachment `1b8aff6a-c6b9-40f6-83d8-185db483cd5b/Pasted text.txt`.

## Global Constraints

- Use `/Users/alon/just4park` on `devloper`; no branches or worktrees.
- Preserve manifest-declared research provenance and exclude the 9,287 unverified labels.
- Keep every current research model experimental and production probability null.
- Effective GIS polling remains exactly 600 seconds; no duplicate poller or active restart.
- No migration or writes against active `just4park`; use a guarded disposable PostgreSQL target.
- No model artifact deserialization unless its trusted path, schema and checksum are validated.
- Preserve the December 10 study plan and all unknown end times/attendance as unknown.

## Review Focus

- Retried response after a successful commit → same cycle ID, no duplicate snapshots.
- Same lot/status/unchanged provider time in a new scheduled cycle → distinct valid sample.
- Reordered or contradictory provider records within a cycle → quarantine and report, never arbitrary winner.
- Corrupt, missing or untrusted model artifact → reject before deserialization.
- Repeated/late evaluation → immutable issued forecast and append-only evaluation versions.

## Files and Responsibilities

- `services/shared/models/public_lot.py`: collection-cycle and occupancy sample provenance fields.
- `services/public_lots_service/services/gis_client.py`, `services/public_lots_service/services/ingestion.py`, `services/public_lots_service/routes/lots.py`: provider refresh marker, cycle identity, atomic/idempotent ingestion.
- `scripts/poll_gis.py`: fixed 600-second schedule, non-overlap, same-cycle bounded retries and diagnostics.
- `services/prediction_service/registry.py`, `shadow_ledger.py`, `shadow_worker.py`, `evaluation.py`: trusted artifact registry, immutable forecast writes, matured outcome matching and reports.
- `alembic/versions/`: one child migration after current single Alembic head.
- `tests/`: controlled source, cycle, migration/registry, shadow and evaluation cases.
- `docs/audits/prediction-v3-checkpoint-05-2026-12-09.md`: live-runtime evidence, December 10 corrected cohorts, rollout package, exact verification and blockers.

## Tasks

### Task 1: Collection-cycle identity and duplicate audit

- [ ] Inspect active Compose/runtime and read-only classify all 552 repeated live identities by actual lot, observed/fetched times and provider payload markers.
- [ ] Write tests for repeated status across new cycles, same-cycle retry, changed status, stable provider timestamps/refresh marker, missing timestamp, late response, contradictory records, recovery, and restart-safe cycle IDs.
- [ ] Implement explicit scheduled cycle UUID, provider refresh marker, source payload hash and unique `(source, cycle_id, lot_id)` identity. Preserve historical rows unchanged.
- [ ] Make retries reuse a cycle ID and upsert a same-cycle snapshot; new scheduled polls create new IDs.
- [ ] Verify 600-second scheduled cadence, fixed-deadline no-overlap, bounded retries/backoff, timeout and per-cycle diagnostics.

### Task 2: Migration and isolated database validation

- [ ] Add one Alembic child migration for cycle/sample provenance and `prediction` registry, forecasts and versioned evaluations.
- [ ] Test one-head graph, fresh upgrade, schema constraints, preserved fixture data, downgrade and re-upgrade in a disposable PostgreSQL target.
- [ ] Do not apply to the active database or restart any service.

### Task 3: Experimental model registry and safe loader

- [ ] Test immutable `(model_id, model_version)`, checksum, schema/horizon, lifecycle and duplicate registration.
- [ ] Implement allow-listed artifact paths and checksum validation before loading; use safe JSON serialization for supported empirical/Markov models and reject arbitrary pickle/joblib.
- [ ] Verify missing/corrupt/schema-incompatible artifacts and recovery/rollback behavior.

### Task 4: Shadow ledger and worker

- [ ] Test immutable idempotent forecast writes keyed by model/version/lot/issue/arrival, nullable production probability, unsupported rows and feature snapshot provenance.
- [ ] Implement a research-only worker scheduled after successful collection, without starting or enabling it in active Compose.
- [ ] Generate only 10/30/60-minute estimates where eligible; persist a null-safe 48-hour 10-minute grid without short-to-long interpolation.
- [ ] Demonstrate restart-safe load/predict/persist against the isolated DB only.

### Task 5: Outcome matching/evaluation

- [ ] Test nearest fetched-time target matching within documented tolerance, mature-only evaluation, provenance, status semantics, duplicate protection and late correction versioning.
- [ ] Implement append-only evaluation records and rolling 24h/48h/7d, lot/horizon summaries; event/ordinary groups remain pending until verified event outcomes mature.
- [ ] Confirm original forecast probabilities never change and missing outcomes remain unresolved.

### Task 6: December 10 event plan correction

- [ ] Re-fetch official schedules and correct venue coordinates, notably the Opera location.
- [ ] Recompute treated sets, overlap contamination and candidate controls; match controls only where history/operating-hour evidence supports it.
- [ ] Save a time-stamped pre-outcome specification, checksum, expected windows and pending outcomes.
- [ ] Keep unknown duration windows null; use only the existing 600-second collector.

### Task 7: Report and verification

- [ ] Re-run the protected 246-test suite plus added tests; run Ruff, format, type checks where configured and `git diff --check`.
- [ ] Record exact target identities, runtime commands proposed (not executed), persisted/evaluated counts, artifacts, test exit codes and decisions.

**Execution ruling:** The spec explicitly says “Start with TASK 01, TASK 04 and the time-sensitive TASK 08” and “Continue through the remaining safe and unblocked work.” Proceed inline in this checkout; no review pause between tasks. Runtime replacement and active schema changes remain outside authorization.
