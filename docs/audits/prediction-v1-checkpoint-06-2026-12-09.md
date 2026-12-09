# Prediction V1 Checkpoint 06 — 2026-12-09

## Implemented

- Added the interpretable V1 historical estimator in `services/prediction_service/v1.py`: deterministic nearest-10-minute half-up horizon rounding, same-lot hierarchical evidence with abstention, weekend isolation, freshness-aware occupancy transition blending, and explicit evidence/context metadata.
- Added checksum-verified JSON artifact creation and loading. The trainer checks the protected consolidated CSV SHA, manifest row count, and dataset version before writing an artifact atomically with mode `0600`.
- Added a local-only `experimental_preview` serving path. It requires development environment, an explicit preview flag, and a checksum-verified artifact. The response is never production-validated; Search V2 production ranking remains behind the existing validated probability gate.
- Added a reproducible forecast-report script for real current lot snapshots, retaining exact ETA/arrival, rounded model horizon, evidence, event metadata, limitations, and a null production probability.
- Added Hebrew experimental labels/disclaimer to the local Search V2 recommendation card and map popup. Probability values are not shown to users.
- Fixed walking-route tuple handling and restored the database-safety test import discovered while reproducing Checkpoint 05 regressions. Fixed pre-event activation when schedule end time is missing; during/post activation remains unknown in that case.
- Extended the proposed registry migration with a validated configuration checksum column. The migration remains unapplied.

## Artifact and data

- Eligible observations used: **11,277** across **54 lots**.
- Protected dataset SHA-256: `a06628d913bd8ee3ad4ee8801d7b1c7dedc19f94d3941b9fcc9db8da0555e093`.
- Artifact is stored outside the repository at `/Users/alon/.just4park-backups/prediction-v3-checkpoint-06-staging/parking-v1-2026-12-09.json`.
- Artifact SHA-256: `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`.
- Artifact loader round-trip verified: 11,277 observations, 54 lots, V1.0.0, and 288 declared 10-minute horizons through 48 hours.
- Historical coverage is limited to six local dates, Monday–Thursday. The estimator does not infer Friday/Saturday from weekday data. Event/closure/access/neighbor context is recorded as evidence where available and does not alter the V1 probability.

## Verification

- Focused backend suite: **94 passed** (`tests/scripts/test_generate_prediction_v1_forecast_report.py`, `tests/prediction_service/test_v1.py`, training, event activation, serving, registry, database safety, and Search V2 endpoint tests).
- Ruff checks, format checks, and `git diff --check`: passed after formatting.
- Search V2 integration test exercises a 27-minute route ETA, preserves the exact arrival timestamp, rounds only the V1 model horizon to 30 minutes, returns an experimental probability, and confirms the production gate remains closed.
- Frontend forecast label and card tests previously passed: **44 passed**.
- No migration rehearsal completed. Creating the isolated PostgreSQL container failed because Docker reported `127.0.0.1:5432` already in use. The failed temporary container was removed. Existing containers, active database, poller, and website were not restarted or modified for this checkpoint.
- The local application runtime was not restarted; therefore this checkpoint verifies the route through the test client, not through the currently running browser service. The forecast report generator is ready to consume a timestamped current-snapshot TSV and the verified model artifact.

## Remaining gates

- Run migration upgrade/downgrade/upgrade against an approved isolated database once a free, guard-compatible host endpoint is available.
- Register the experimental model and create/evaluate persisted shadow forecasts only after that rehearsal.
- Generate the real-lot 48-hour CSV from a fresh database snapshot and inspect the result before local runtime preview.
- Production validation, active DB migration, poller restart, promotion, and deployment remain outside this checkpoint.
