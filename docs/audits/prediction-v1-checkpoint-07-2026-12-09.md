# Prediction Engine V1 Checkpoint 07

Date: 2026-12-09 (Asia/Jerusalem)

## Git and workspace

- Checkout: `/Users/alon/just4park`
- Branch: `devloper`
- HEAD observed during this checkpoint: `78c73e4652ad6393d36fcef3eb4a32c799fe38c9` (`origin/devloper` at the same commit).
- The branch advanced during this work. Commit `78c73e4` includes the real-lot CSV/JSON forecast reports and several other files. Those changes were not committed by this checkpoint run.
- Local modifications observed at the end include concurrent changes to `alembic/env.py`, `scripts/database_target_guard.py`, `tests/test_database_target_guard.py`, and `tests/appeals_service/conftest.py`, plus the walking tuple compatibility fix in `services/public_lots_service/routes/lots.py` and the HTTP evidence JSON. Preserve these local changes.
- The current working tree was not clean. No branch switch, merge, deployment, push, or active runtime replacement was performed.

## V1 policy and artifact

- Recomputed SHA-256 for the existing protected artifact: `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`.
- Model: `parking-availability-v1` version `1.0.0`, 11,277 eligible historical rows, 54 lots. Protected dataset SHA-256: `a06628d913bd8ee3ad4ee8801d7b1c7dedc19f94d3941b9fcc9db8da0555e093`.
- The supported horizon declaration spans 10 through 2,880 minutes at 10-minute steps. The estimator rounds exact ETA using nearest-10-minute half-up policy while preserving candidate arrival time.
- The current occupancy weight anchors in code are 10m 45%, 20m 37.5%, 30m 30%, 60m 15%, 90m 10%, 120m 5%, and 180m+ 0%. The combination is `(1-w) * P_history + w * P_current` when both estimates are available; stale or absent current evidence is withheld and history is renormalized. Weather is not a model feature.
- Historical coverage remains six local dates, Monday through Thursday. The V1 model abstains on unsupported weekend evidence; zero remains distinct from null.
- The image loaded the JSON artifact through the trusted checksum loader from a bind mount inspected with `RW=false`. Repeated inference for `tlv_10`, ETA 27 minutes, produced the same probability on both calls: `0.7957236842105263`, with 30-minute model horizon. It used historical probability `0.8421052631578947`, conditional current probability `0.6875`, and weights 70%/30%.

## PostgreSQL conflict and isolated migration rehearsal

- Host inspection showed no `lsof` process for port 5432, but `netstat` showed a wildcard TCP listener with PID 0 on IPv4 and IPv6. Docker Desktop's virtualization backend owns the host-side reservation; Docker's container listing showed no published 5432 mapping. No existing service was stopped.
- Resolution: an internal Docker network `just4park-v1-migration-net` with a disposable `pgvector/pgvector:pg16` container. It published no host port and used tmpfs at `/var/lib/postgresql/data`. The migration runner shared that container's network namespace, so its guarded URL was `127.0.0.1:5432/just4park_test` without host publication.
- Database: `just4park_test`; owner and migration role: `just4park_test_runner`, non-superuser. The complete guard accepted `JUST4PARK_DATABASE_CLASS=ci`, `CI=true`, matching URL/database/role/owner, loopback server address, PostgreSQL port 5432, and current Git revision. A standalone `vector` extension was preinstalled by the temporary database administrator before running migrations.
- Fresh `alembic upgrade head` completed to `d6e7f8a901b2`. `alembic downgrade c5d6e7f8a901` and re-upgrade to head both completed. The final version row was `d6e7f8a901b2`.
- A representative `public_lots` row and `occupancy_snapshots` row existed at `c5d6e7f8a901`; after upgrade the snapshot remained `AVAILABLE` and retained its row. Read-only catalog inspection confirmed `uq_snapshot_cycle_lot`, the model registry primary unique index, shadow forecast prediction ID primary key and target uniqueness index, shadow evaluation uniqueness, foreign keys, and the maturity index.
- No active database migration was run. No real historic data was copied into this temporary test database. The migration ledger was not populated with an actual registered model or shadow forecast.
- The temporary database container and both task-created networks were removed after the rehearsal. No active or unrelated container/network was removed. The locally built runner/backend images are retained for inspection.

## Runtime and live data

- Active Public Lots container at inspection: `just4park-public-lots-service-1`, image `sha256:062a08095d0f7dd2daea56c60f3c223b829f447339fe46adf3f285a8fa5cb590`, label revision `ed403fe-dirty`. It predates current HEAD `78c73e4`.
- In the active container `services.prediction_service.serving` existed, while `registry` and `v1` modules did not. Effective values read without exposing secrets: `ENV=dev`, `PREDICTION_MODE=disabled`, `PREDICTION_RELEASE_GATE_PASSED=false`. The older image did not define the V1 preview settings, and no artifact was mounted there.
- Existing active `/health` returned HTTP 200 and `{"status":"ok","service":"public-lots-service","db":"up"}`. The active Search V2 model preview therefore remains unavailable until an approved service replacement.
- A separate backend image was built from the then-current checkout and labeled `fd7de058-dirty`; image ID `sha256:9d0090e34771e39acdec57b35bf071d862169f34935a24dcfe124c05830f0741`. It has the V1 modules and ran on an isolated database and isolated loopback port 18002. The artifact was mounted read-only. This image predates the later route tuple fix and the concurrent HEAD advance; rebuild from the final reviewed source before considering activation.
- Real live occupancy was queried read-only from the active root Compose database, limited to the 54 manifest-eligible lot IDs and snapshots fetched within 10 minutes of issuance. There were 54 fresh lots at issuance. GIS poller logs show successful cycles at 10:02:43Z, 10:12:44Z, and 10:22:51Z, each returning HTTP 200 with 94 lots upserted, 94 snapshots created, and 594 forecast bins. The poller was not restarted.
- The 702-row live experimental report includes 13 requested horizons for each of the 54 real lots: 648 supported experimental estimates and 54 unsupported nulls. These are not evaluated outcomes; `evaluated_forecasts=0`. Probabilities are never marked production. The 54 nulls are consistent with unsupported weekend evidence at the end of the 48-hour sample horizon.
- CSV report: [prediction-v1-live-forecasts-checkpoint07-2026-12-09.csv](/Users/alon/just4park/docs/audits/prediction-v1-live-forecasts-checkpoint07-2026-12-09.csv).
- JSON report: [prediction-v1-live-forecasts-checkpoint07-2026-12-09.json](/Users/alon/just4park/docs/audits/prediction-v1-live-forecasts-checkpoint07-2026-12-09.json).
- CSV/report digest: `4ab74e2e0a897fbac2730744d4432cf3551c672b860ead1c93c2070d7ae24283`.

## Actual HTTP and Search V2

- The isolated image served `/health` with HTTP 200 and DB status `up`.
- An authenticated HTTP `POST /v1/lots/search/v2` used a real lot (`tlv_10`, בזל) and its real GIS `LIMITED` snapshot copied into the isolated database. A manual arrival time 27 minutes ahead was preserved exactly. Response fields included `horizon_minutes=27`, `model_horizon_minutes=30`, probability `0.8238970588235294`, `serving_mode=experimental`, `model_version=1.0.0`, and `validated_for_production=false`.
- At request time the copied live observation was stale (`freshness_minutes` about 18.5); current-state contribution was withheld, and the forecast used historical evidence. No AWS route call was made (`routing_enabled=false`); this exercised the manual-arrival path, not candidate-specific driving ETAs.
- The isolated backend container was restarted. After restart, `/health` returned 200 and the same HTTP search again returned version 1.0.0, experimental mode, 27-minute exact horizon, 30-minute rounded horizon, probability `0.8238970588235294`, and `validated_for_production=false`.
- Sanitized request/response evidence: [prediction-v1-search-v2-http-checkpoint07.json](/Users/alon/just4park/docs/audits/prediction-v1-search-v2-http-checkpoint07.json).
- The production release gate stayed false. Experimental probability did not enter production ranking.

## Frontend, 48-hour grid and lifecycle

- Forecast label and recommendation card tests: **48 passed**. `npm run build` passed, including TypeScript project build and Vite production bundle.
- A separate Vite frontend was started on port 15199 with its lots API proxy pointed to the isolated backend port. No browser session or screenshot was captured, and no Search V2 result was verified visually. The active site at 5199 was not changed.
- The 13-horizon report above is not the complete rolling 10-minute grid. No 15,552-row 48-hour grid or forecast charts were generated in this checkpoint.
- Registry persistence and a scheduled shadow worker remain unimplemented. Migration tables exist only in the disposable database rehearsal. There are zero persisted live shadow forecasts, zero real evaluations, and zero matured real outcomes.
- The December 10 event study plan was preserved. Event metadata is contextual and does not change the V1 probability; attendance and access/closure data remain partial or unknown.

## Tests and checks

- Backend focused prediction, training/reporting, event activation, serving, registry, database safety, and Search V2 endpoint suite: **94 passed** at the time of that run. The four Search V2 tuple-unpack failures surfaced on a later rerun and were fixed by accepting both two- and three-item walking results; the rerun returned **94 passed in 51.38s**.
- Current target guard and database safety tests: **22 passed**.
- Frontend forecast label and recommendation card tests: **48 passed**.
- Frontend TypeScript and production build: passed.
- Ruff lint checks passed for changed Python files. Ruff format check passed for the route fix. The formatter also reported pre-existing formatting differences in concurrent edits to `alembic/env.py` and `scripts/database_target_guard.py`; those files were left untouched. `git diff --check` passed.
- Full repository-wide test suite, Playwright/browser E2E, GIS-specific tests, and complete failure-count reconciliation from Checkpoint 05 were not run here. Do not describe the repository as fully green.

## Local activation and rollback plan

The active container is not ready for activation. Its image predates V1 modules, current Git HEAD advanced during work, and the tested image predates the final walking tuple fix. Keep the release gate false.

After review and owner approval for replacing only `public-lots-service`, build a new image from the reviewed `devloper` checkout. Mount the approved artifact read-only at `/models/parking-v1.json` and set:

```text
ENV=dev
PREDICTION_MODE=experimental_preview
PREDICTION_RELEASE_GATE_PASSED=false
PREDICTION_V1_PREVIEW_ENABLED=true
PREDICTION_V1_ARTIFACT_PATH=/models/parking-v1.json
PREDICTION_V1_ARTIFACT_ROOT=/models
PREDICTION_V1_ARTIFACT_SHA256=6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216
```

Recreate only `public-lots-service` after verifying Compose project, image revision, service port 8002, DB target, artifact mount and effective settings. Then check `/health`, issue an authenticated Search V2 request with a manual arrival override and a route-derived ETA case, and verify the response mode is experimental and `validated_for_production=false`. Verify the local Search V2 card and map before considering the preview complete.

Rollback is service-scoped: retain the previous image ID and service configuration; stop the newly created `public-lots-service` container and recreate that service from its prior image/configuration. Do not roll back or restart PostgreSQL, GIS poller, frontend, or other containers as part of that procedure. No active DB migration is needed for standalone JSON inference. If persistent registry/shadow storage is later required, first back up the active DB, obtain migration approval, apply `alembic upgrade head` only after source revision and DB guard verification, and roll back with `alembic downgrade c5d6e7f8a901` only if the registry/shadow tables contain no records. Do not use rollback after real shadow data has been written without a reviewed recovery plan.

## PRED-001 through PRED-017 status

| ID | Status | Checkpoint 07 evidence |
|---|---|---|
| PRED-001 | YELLOW | Existing architecture and runtime audited; active image is stale relative to V1. |
| PRED-002 | GREEN | Consolidated, manifest-eligible dataset and artifact checksums verified. |
| PRED-003 | YELLOW | Three recent 600-second poll cycles succeeded; longer-term alerts and weekend readiness are not established. |
| PRED-004 | GREEN | Snapshot fetched time and stale state retained separately from provider observation time. |
| PRED-005 | YELLOW | Event plan retained; recurring source ingestion remains absent. |
| PRED-006 | RED | No durable event revision/cancellation ingestion. |
| PRED-007 | YELLOW | Event timing/context is recorded but does not influence probability; no effect estimate. |
| PRED-008 | RED | No route/entrance closure integration. |
| PRED-009 | YELLOW | V1 history and freshness features run; broader contextual feature joins remain partial. |
| PRED-010 | RED | No matured matched event/control outcomes. |
| PRED-011 | GREEN for configured experimental policy | Occupancy decay anchors and blending verified; no independent validation of the weights. |
| PRED-012 | YELLOW | V1 provides a baseline; no new tournament or prospective calibration. |
| PRED-013 | YELLOW | 648 supported forecasts in a real-lot horizon sample; complete 48-hour grid not generated. |
| PRED-014 | YELLOW | Registry/shadow schema rehearsed; no registered model, worker, persisted prediction or real evaluation. |
| PRED-015 | YELLOW | Isolated HTTP Search V2 inference works for a manual arrival; active backend/frontend and candidate-specific routing preview are not activated. |
| PRED-016 | YELLOW | Focused backend/frontend checks pass; full repository suite and browser E2E not run. |
| PRED-017 | EMPTY | No production approval requested or applied; release gate remains false. |
