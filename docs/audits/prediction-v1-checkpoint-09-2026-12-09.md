# JUST4PARK Prediction V1 — Checkpoint 09

**Date:** 2026-12-09 (Asia/Jerusalem)  
**Scope:** local activation readiness, active database protection, migration rehearsal, runtime and shadow-forecast readiness.  
**Decision:** **HOLD — do not migrate or activate.** A consistent backup of the active database and a successful isolated restore rehearsal are prerequisites and are not yet complete.

## Repository and image provenance

- Active checkout: `/Users/alon/just4park`; branch `devloper`.
- HEAD at report time: `ce9491f23273f91a1b19d460eb016c39710574e6`; branch is ahead 2 of `origin/devloper`.
- Uncommitted checkpoint changes: `scripts/database_target_guard.py` and `tests/test_database_target_guard.py`. These permit a revision-neutral upstream PostgreSQL image while still requiring the checkout Git revision and validating a Compose revision label when present. The adjustment has focused tests; it is not committed.
- Prediction image `just4park-prediction-v1-checkpoint09:40b43fb-dirty`: `sha256:22bc28ecba10a0a91d66097f939ab573a3ac3d526e567c6d64728be6a0c77d36`, label `org.opencontainers.image.revision=40b43fb-dirty`. This image predates current HEAD and must not be treated as its build.
- No push, active service restart, deployment, active migration, or active shadow write was performed.

## Runtime and active database

- The root Compose website at `http://127.0.0.1:5199/`, Public Lots API on `127.0.0.1:8002`, and the root PostgreSQL service are the authorized local runtime. Read-only checks returned HTTP 200 for the site, `/health`, and `/api/lots/health`.
- Active DB identity: `just4park`, PostgreSQL 16.16, host port 5433; current Alembic revision `b7c9d1e4f602`. Latest read-only counts: 145 public lots and 7,241 occupancy snapshots.
- Current schema has no `collection_cycle_id`, `prediction.model_registry`, `prediction.shadow_forecasts`, `prediction.shadow_evaluations`, or `appeal_evidence_documents`.
- Active backend image is still old source `ed403fe-dirty`. Its prediction mode is `disabled`, release gate is false, and it has no V1 registry module.
- Active GIS poller is also old source `ed403fe-dirty`; it does not send `X-Collection-Cycle-Id` or scheduled timestamp. The new backend may accept requests without the ID, but per-cycle de-duplication will not work until a separately approved poller replacement. Do not restart or replace it as part of this checkpoint.

## Migration and backup readiness

- The current migration head is `a7b8c9d0e1f2`, following `c5d6e7f8a901` and `d6e7f8a901b2`. The latest head adds `appeal_evidence_documents` for concurrent Appeals work; it must be included in any target validation and migration plan.
- Isolated rehearsal on disposable tmpfs PostgreSQL reached the prediction migrations and exercised downgrade/re-upgrade through D6. A later isolated full-head upgrade also ran the current Appeals migration. These are schema migration rehearsals, **not** an active-database backup/restore test.
- A registry insertion defect was fixed upstream at `435dcad`: `trained_at` now uses a datetime for PostgreSQL `timestamptz`. After the fix, focused registry/shadow/V1 tests passed (24 passed), including duplicate-registration handling and artifact checksum rejection. Registry insertion passed against the exact manually created table schema; it was not yet combined with a restore of the latest fully migrated database.
- No current backup of the active database was found. Existing files under `/Users/alon/.just4park-backups` were made from the historical `just4park-recovered-postgres-1`, have mode 644, and manifests show 94 lots / 20,304 snapshots, unlike the active database. They are not valid substitutes. `scripts/backup_db.sh` defaults to that historical container and must not be run as-is.
- Therefore active migration is **not ready**. No Alembic command was run against the active database.

### Required backup/restore rehearsal before Gate A

After explicit owner authorization, create a mode-700 protected directory outside Git and a custom-format dump of the active `just4park-postgres-1` database. Because the GIS poller continues to write, take a repeatable-read exported PostgreSQL snapshot, use that snapshot for `pg_dump`, and collect identity and row counts from the same snapshot. Record the dump SHA-256 and manifest; validate it with `pg_restore --list`; restore into a disposable tmpfs pgvector PostgreSQL instance; compare database identity-independent schema, row counts, constraints, indexes, and representative snapshot rows. Keep the original dump unchanged. Do not use the historical default target in `scripts/backup_db.sh`.

Only after this restore rehearsal passes should Gate A be presented for an active migration from `b7c9d1e4f602` to `a7b8c9d0e1f2` using the guarded development target. After Gate A, backend replacement, poller replacement, and persistent shadow writes each need their own explicit approval. The poller update is required for cycle-ID deduplication.

## Prediction model and evaluation

- Checkpoint 08 V1 artifact: model `1.0.0`, 54 lots, 11,277 training rows; training cutoff `2026-12-03T13:35:25.496777+00:00`; artifact SHA-256 begins `6888f6a` and dataset SHA-256 begins `a06628d`.
- Forecast grid: 15,552 rows, 11,340 supported and 4,212 null (72.9167% coverage). Unsupported cells are concentrated on Fridays due to missing weekend history. Evaluated forecasts/outcomes: 0; outcome metrics are not established.
- Existing rolling-horizon weights: 10m 45%, 20m 37.5%, 30m 30%, 60m 15%, 90m 10%, 120m 5%, 180m+ 0%.
- Live occupancy contribution beyond 120 minutes is zero. Do not present the model as production-validated or calibrated without matured outcomes.

## Event-study data protection and schedule notes

- Frozen plan checksum remains `5f07e83a57e2dd6bada5da98f67231b7265c8006af9387d4a4be0e4bd068b97f`; 1,536 rows, 9 events, 51 treated event-lot pairs, 205 candidate controls. All nine attendance values are unknown; four events lack end times; 327 rows are blocked for unknown event end; all outcomes remain immature. The plan was not edited.
- Candidate controls may be contaminated by overlapping event exposure; the plan marks radii provisional at 1 km. Recheck treatment/control distances and exact event end times before interpreting an event study.
- Official Cameri listings show Dec 10 performances at 10:30, 13:30, 16:30 and 20:00. Official Habima listings show Dec 10 events from 17:30 through 21:30. The Opera schedule page did not provide a verifiable exact Dec 10 start in the reviewed page; a secondary report describes Dec 7–10 performances, so exact time and location match remain unverified. No outcomes are mature yet.

## Verification evidence

- `uv run pytest -q tests/test_database_target_guard.py`: 17 passed.
- `uv run pytest -q tests/prediction_service/test_registry.py tests/prediction_service/test_shadow_worker.py tests/prediction_service/test_v1.py`: 24 passed.
- Focused SearchV2/ranking/routing/artifact/serving run: 62 passed, 26 setup errors because `JUST4PARK_DATABASE_CLASS` was unset; it did not use or modify the active DB.
- Isolated Appeals setup failed with `InvalidPasswordError` for the supplied non-superuser runner; no permission was changed and no Appeals DB test ran.
- Previous broad-suite baseline: 1,019 passed, 6 live AI tests failed with provider `Invalid bearer token`, 31 Appeals setup errors because `APPEALS_ISOLATED_TEST_DATABASE_URL` was unset, 4 skipped. This is not a green full-suite result.
- `git diff --check` passed for the checkpoint guard adjustment. Active Compose services were not restarted.

## Gate register

| Gate | State | Evidence / next action |
|---|---|---|
| A — active database migration | **NOT READY** | First authorize and complete protected active-database dump plus isolated restore rehearsal; then request migration approval against exact head `a7b8c9d0e1f2`. |
| B — backend image replacement | **NOT RUN** | Requires separate owner approval after Gate A; candidate image is stale relative to current HEAD. Rebuild from exact reviewed commit first. |
| Poller cycle-ID replacement | **NOT RUN** | Requires separate approval; current poller sends no cycle ID, so dedup protection is inactive. |
| C — persistent shadow forecasts | **DISABLED** | No active registry/forecast tables or shadow records; enable only after migration and approved runtime checks. |
| Backup/restore | **BLOCKING** | No valid active DB dump or restore rehearsal exists. |
| Event outcomes | **PENDING** | Frozen plan preserved; all 1,536 outcomes are immature. |

## Rollback boundary

Before any persistent shadow writes, migration rollback would remove the new Appeals evidence table, prediction registry/forecast tables, and collection-cycle column when reverting through the three pending revisions. Preserve the protected source dump and document any newly written rows before considering rollback; never downgrade automatically after records exist. Runtime rollback must retain the current active images and volumes. No rollback action was taken.
