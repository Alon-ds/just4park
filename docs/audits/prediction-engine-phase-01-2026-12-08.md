# Prediction Engine V3 — Phase 01 Audit

**Task:** PRED-001 — Git and existing implementation audit  
**Date:** 2026-12-08  
**Repository:** `/Users/alon/just4park`  
**Branch:** `devloper`  
**Audited HEAD:** `f6fb46216536c71f18ab19fe05cf5eb5ff133f89` (`test: add runtime configuration tests for Docker Compose services`)  
**Working tree before this report:** clean

This is a source and history audit. No branches were changed, no historical commits were transferred, no database was modified, and no runtime was restarted. “Verified” below means verified in the checked-out source or tests, not verified in a running production service.

## Existing implementation and capability matrix

| Capability | Status | Evidence and limits |
|---|---|---|
| Candidate-specific parking arrival forecast contract | Implemented and verified in source/tests | Search V2 builds a request per candidate and `services/prediction_service/serving.py` preserves current occupancy separately from arrival prediction. Unsupported horizons abstain. See `routes/lots.py` and `tests/public_lots_service/test_search_v2_endpoint.py`. Runtime behavior was not exercised in this phase. |
| Fail-closed serving modes | Implemented and verified in source/tests | Modes include disabled, development-only synthetic, shadow, and validated real. The default configuration is disabled. Shadow outputs are not user-facing; the production response only permits a probability for `validated_real`. |
| Existing GIS occupancy source | Implemented; live operation unverified | Public Lots reads layer 970 and writes `occupancy_snapshots`; the Compose poller targets the local ingest API. No container or live database was inspected for this phase. |
| Approved 600-second polling interval | Partially implemented | `docker-compose.yml` sets `GIS_POLL_INTERVAL_SECONDS=600`. But `scripts/poll_gis.py` defaults to 120 seconds, and `services/prediction_service/sources.py` describes layer 970 as 120 seconds. The effective deployed interval is not proven by source configuration alone. |
| Occupancy observation persistence and history | Implemented; lineage incomplete | `OccupancySnapshot` stores lot, observed/fetched timestamps, status, confidence, source and optional free spots. It has no provider observation ID/revision or source payload. GIS ingestion creates a snapshot on each poll; repeated provider observations can therefore produce duplicate rows. |
| Historical export | Implemented and tested in source suite | `scripts/export_occupancy.py` is read-only and exports occupancy snapshots. It does not itself inventory all backups or establish real/synthetic provenance for every input. |
| Forecast training bins | Implemented; separate legacy heuristic | `public_lots_service/services/forecast_training.py` deduplicates by lot and observed time for aggregation and computes recency-weighted weekday/hour bins, but maps AVAILABLE/LIMITED/FULL to 0.25/0.75/1.0. It is not the V3 binary availability probability model and prunes snapshots older than 90 days when its prune function is called. |
| V3 observation normalization and AS-OF tournament | Partially implemented; critical gap found | `tournament.py` validates observed ≤ fetched, quarantines same-time conflicting statuses, and constructs chronological examples. However, `normalize()` silently substitutes `observed_at` when the `fetched_at` column is absent. This violates the V3 requirement that missing fetch provenance must not fall back to observation time. Revision selection and target matching need continued adversarial review in PRED-004. |
| Read-only audit and quality diagnostics | Implemented; operational results unverified | `pipeline.py` has in-memory deduplication, validation, lot eligibility, coverage and gap calculations. It is not shown wired to a reproducible database audit command in the active runtime. Existing audit documents report historical counts but are dated snapshots, not a fresh current DB read. |
| Synthetic research tournament | Implemented and verified by tests | `research.py` explicitly labels its data synthetic-only; its results cannot activate release. The real-data chronological tournament is in `tournament.py` and is a separate path. |
| Release gate and readiness diagnostics | Implemented and verified by tests | `validation.py` is fail-closed and checks real-data volume, coverage, temporal holdout, calibration and review evidence. Existing documentation reports the gate closed. |
| Versioned durable model registry | Missing in active checkout | No registry implementation or registry migration is present in `services/prediction_service/` or Alembic. `docs/coordination/task-status-register.md` lists DB-backed registry persistence as EMPTY. Artifact bytes/hash can be produced by the tournament but are not durably registered or loaded by serving. |
| Shadow forecast persistence | Partially implemented, broken if invoked against current migrations | `shadow_ledger.py` writes `prediction.shadow_forecasts`, but no checked-in migration creates that table. There is no verified call site recording predictions and attaching real outcomes. |
| Event/calendar/closure source registration | Implemented as discovery metadata only | `sources.py` lists candidate GIS layers, Hebcal, and venue/catalog sites; entries are disabled. The migration creates raw-record, calendar, and event tables, but there is no active provider ingestion graph or Search V2 join. |
| Event spatial/temporal features | Partially implemented | `context.py` has event selection and distance helpers for supplied records; this is not a persisted, verified event feed and its helper does not implement the approved attendance-based 1 km/2 km policy. |
| Weather exclusion | Implemented in product decision/config scope | The V3 decision explicitly excludes weather from prediction. No weather provider is connected to the engine. |
| Search V2 forecast integration | Implemented; production model path unavailable | `routes/lots.py` constructs per-candidate arrival requests and calls `predict_availability_batch`. It does not supply a validated model mapping at that call site; no production artifact is registered/loaded. The release gate remains closed, so the app correctly abstains from a real availability probability. |
| Database schema for prediction contextual raw data | Implemented by one migration; runtime migration state unverified | `b8d7e4f90123_prediction_foundation.py` adds `prediction.data_sources`, `ingestion_runs`, `raw_records`, `calendar_days`, and `events`. It does not add a durable registry or shadow table. |

## Reuse plan

1. Keep `services/prediction_service/serving.py` and the Search V2 candidate-specific arrival contract as the only online prediction interface. Do not add a parallel serving engine or per-card endpoint.
2. Reuse `tournament.py`, `validation.py`, `evaluation.py`, and `diagnostics.py` for real-data evaluation and release gates, after repairing the missing-`fetched_at` fallback and completing AS-OF/revision checks in the relevant later phase.
3. Reuse the existing layer 970 GIS client and Public Lots ingestion for occupancy collection; align all configuration and source metadata to exactly 600 seconds and add durable source-observation identity only after the history-preserving plan is reviewed.
4. Treat `forecast_training.py` and `context_forecast.py` as existing legacy/experimental behavior, not as a substitute for V3 probability forecasts. Preserve their current use until integration tests establish an explicit replacement path.
5. Extend the isolated `prediction` schema and existing raw/context tables when PRED-006/PRED-014 reach that work. Do not add an in-memory competing registry or activate new providers in PRED-001.
6. Keep `PREDICTION_MODE=disabled` and the release gate closed until real observations, point-in-time evaluation, durable artifacts, and independent validation satisfy the release criteria.

## Historical Git review

Read-only local-ref inspection found the active `devloper` branch and historical `integration/canonical-5199` ref; neither was changed. Relevant prediction history visible in refs includes:

- `cc1747f` — historical read-only occupancy export foundation.
- `8a86485`, `f0badcb`, `28a6b98` — historical forecast/research/tournament work.
- `785094b` — historical statistical baseline, registry and shadow evaluation work; the current checkout does not contain its registry module.
- `bdaf972` — context-provider verification and handoff documentation.
- `f616c63` — candidate-arrival forecast integration.
- Remote branch `origin/codex/prediction-asof-remediation-20261208` contains commits `ab1a14d`, `2d06fa7`, and `391701d` for AS-OF correction handling. These were inspected only as refs/log entries, not checked out or applied.

The repository's checked-in history does not identify PR #49/#82/#107 metadata directly in commit subjects. Existing handoff/audit docs discuss forecast-shadow work and the AS-OF remediation, but exact PR contents and GitHub review state were not fetched in this phase. No historical commit was cherry-picked or merged.

## Phase 01 findings and handoff

PRED-001 establishes that substantial forecast contracts, research code, gates, export tooling and GIS ingestion already exist, so the V3 work should extend those components. The main implementation risks to address in their designated phases are: the 600/120-second interval mismatch; duplicate snapshots without provider observation identity; missing `fetched_at` fallback in `tournament.normalize`; lack of durable model registry and shadow table/runtime wiring; and discovery-only contextual providers. Historical reports are evidence snapshots and should not be treated as current database inventory.

## Verification

- `uv run pytest -q tests/prediction_service` — **149 passed** in 126.50 seconds.
- Combined prediction, GIS, export, and forecast command — **169 passed, 27 errors** in 155.32 seconds. The DB-backed fixtures targeted `localhost:5433/just4park_test`; Docker metadata identifies port 5433 as `just4park-recovered-postgres-1`, Compose project `just4park-recovered`, working directory `/Users/alon/Desktop/just4park-canonical-5199`. PostgreSQL returned `the database system is in recovery mode` during fixture setup. No fixture query completed, and no database write or container restart occurred. This historical runtime was not queried as a data source. Those integration tests remain unverified and must be rerun against an isolated database created from the active checkout when its test DB is healthy.
