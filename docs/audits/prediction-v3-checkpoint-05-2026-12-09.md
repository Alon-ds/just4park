# JUST4PARK Prediction V3 — Checkpoint 05

**Status:** partial engineering checkpoint; no production predictions, active database migration, collector replacement, or worker activation.

**As of:** 2026-12-09 11:26 Asia/Jerusalem  
**Checkout:** `/Users/alon/just4park`  
**Branch and tested tree:** `devloper`, HEAD `fd7de05881eb0df1abfc11d497f3a0aef1d485eb` (`origin/devloper` at verification). Local formatting edits remain in `scripts/poll_gis.py`, `services/public_lots_service/services/ingestion.py`, and `tests/prediction_service/test_registry.py`; owner changes in `README.md` and `scripts/aws_routing_up.sh` were left untouched.

## Evidence and implementation

### Collection identity and collector

- The active PostgreSQL identity read-only was `just4park` / `postgres`, primary (`pg_is_in_recovery=false`), Alembic revision `b7c9d1e4f602`.
- Current live snapshots: 5,455 rows across 145 lot IDs; latest fetch `2026-12-09 09:22:31.519980+00`; 94 rows fetched within ten minutes.
- The repeated `(lot_id, observed_at, source)` count is 276 groups / 552 extra rows. No repeated `(lot_id, fetched_at, source)` keys were found (0 groups / 0 extra rows). In each previously inspected repeated group, fetch times differed while provider timestamp and status stayed constant. These are distinct successful polls, not proven duplicate samples. Historical records lack cycle identity, provider layer-refresh marker and payload revision, so per-request provenance cannot be reconstructed retroactively.
- Added optional `collection_cycle_id` to occupancy snapshots and a unique `(collection_cycle_id, lot_id)` constraint. A scheduled sample may repeat the same provider status/timestamp; replays of the same identified cycle are idempotent. Historical rows remain untouched. Provider refresh timestamp and record revision remain unavailable and are not fabricated.
- Poller default is 600 seconds and non-600 values are rejected. Requests carry a cycle UUID and scheduled timestamp; up to three attempts reuse the UUID with bounded 2s/4s backoff. The loop advances on a fixed schedule and skips missed slots instead of bursting. HTTP timeout remains bounded at 30 seconds. A durable cycle-status/attempt telemetry table, missed-window monitor, last-success gauges and per-lot freshness alerts are still missing.
- Current poller evidence: container `521ade47ff33054c50f867c34a972b921c7be141a1a72d524c31b669ea2ff0e9`, image ID `sha256:461d42f74fc4f136987993d066a44d921d72007bea509d8d6163ac7029462929`, image label digest `sha256:4e259821ce4b556901a914f8f95c72639d5b1dafc2763882129b415bd09da9b7`, Compose project `just4park`, service `gis-poller`, source label `ed403fe-dirty`, restart count 0. The container logs contain 58 success lines and 9 failure lines in the retained window; these are log lines, not a provider-side audit of unique cycles. The DB’s most recent snapshot is the last confirmed successful write.
- Protected pre-upgrade dump SHA-256 remains `2eff95b0e4cac7eaf7928dd521bf817c0ab70db4cea420c524b70b0b0c32faf1`.

### Registry, forecast ledger, evaluation

- Added one Alembic child migration after `b7c9d1e4f602` for cycle identity, then `prediction.model_registry`, `prediction.shadow_forecasts`, and versioned `prediction.shadow_evaluations`. `alembic heads` reports one head: `d6e7f8a901b2`.
- Added a checksum-verifying loader restricted to `.json` artifacts below an explicitly trusted directory and a known JSON format. It does not deserialize pickle/joblib. Added immutable registration insert logic and deterministic nearest-observation matching (±300 seconds; source limited to live/CV; `AVAILABLE`→true, `FULL`/`CLOSED`→false, `LIMITED`/`UNKNOWN` remain non-binary).
- **Not complete:** migrations were not applied to any database or tested through isolated PostgreSQL upgrade/downgrade; no model was registered or loaded from the protected artifacts; no forecast was persisted (0); no outcome was evaluated (0); no worker/restart lifecycle was run. The existing serving output is not connected to the new ledger, and collector attempt counters/telemetry are absent. Pending evaluations are therefore not enumerable; December 10 outcomes remain pending.
- All current models remain experimental. The production-release gate was not changed; weather remains excluded. No production prediction was emitted or activated.

### December 10 prospective event study

- Saved [Checkpoint 05 event plan](prediction-v3-checkpoint-05-event-study-plan-2026-12-10.csv), preserving 1,536 phase rows, 9 scheduled sessions, 51 event/treated-lot pairs, and 205 geographically associated candidate-control pairs. SHA-256: `5f07e83a57e2dd6bada5da98f67231b7265c8006af9387d4a4be0e4bd068b97f`.
- Schedule review used official [Cameri calendar](https://tickets.cameri.co.il/order/), [Habima calendar](https://tickets.habima.co.il/order/), and [Israeli Opera calendar](https://tickets.israel-opera.co.il/order/). The plan uses the corrected Opera venue coordinate `32.0736551132, 34.7657243897`. Published durations are retained for Blue Bird (75m), *הנערה מהדואר* (105m), and *יתוש בראש* (90m); unverified end times remain blank. Attendance remains unknown, therefore the provisional 1km radius applies. Activation is event metadata, not probability of a full lot.
- Candidate controls remain candidates: they are not 205 distinct unaffected lots, and historical availability/hour/operating-characteristic matching and lot/time overlap checks have not been completed. Event and post-event windows remain blocked where the official end time is unknown. No outcomes have been observed in this pre-event plan.

## PRED-001–017 register

| ID | Status | Checkpoint 05 update |
|---|---|---|
| PRED-001 | YELLOW | Prior audits preserved; Checkpoint 05 implementation added, lifecycle still incomplete. |
| PRED-002 | GREEN | Prior consolidated dataset and provenance classifications unchanged. |
| PRED-003 | YELLOW | 600s default, cycle header, bounded same-cycle retry; durable run telemetry and runtime replacement pending. |
| PRED-004 | YELLOW | New samples distinguished from retries; historical identities remain unresolved. |
| PRED-005 | YELLOW | Official event calendars rechecked; ongoing source ingestion absent. |
| PRED-006 | RED | Event plan exists; durable event revisions/cancellation ingestion not implemented. |
| PRED-007 | YELLOW | Corrected Opera coordinate and prospective mapping retained; no causal event feature or effect estimate. |
| PRED-008 | RED | No verified route/entrance closure exposure integration. |
| PRED-009 | YELLOW | Point-in-time event/closure context joins are not implemented in inference. |
| PRED-010 | RED | No matured matched event/control outcomes. |
| PRED-011 | YELLOW | Prior descriptive occupancy evidence unchanged; no additional validation. |
| PRED-012 | YELLOW | No new model tournament; candidate gains and research limitations remain as in Checkpoint 04. |
| PRED-013 | YELLOW | Existing 162 experimental 10/30/60 estimates retained; 15,390 unsupported slots remain null; none validated. |
| PRED-014 | YELLOW | Registry schema and safe JSON loader prepared; no actual registration/restart recovery demonstrated. |
| PRED-015 | YELLOW | Search V2 contract and production gate unchanged; no user-facing model integration. |
| PRED-016 | YELLOW | Focused tests pass; full suite has collection/setup and unrelated failures (details below). |
| PRED-017 | EMPTY | Runtime migration/activation requires owner approval; no statistical weights or release state changed. |

## Tests and remaining work

- Focused command with protected test DB: `JUST4PARK_DATABASE_CLASS=test .venv/bin/pytest -q tests/test_gis_poller.py tests/public_lots_service/test_gis_freshness.py tests/prediction_service/test_registry.py` — **16 passed**.
- Full collection fails before execution in `tests/shared/test_database_safety.py`: it imports missing `_validate_test_database_name` from `tests.conftest`.
- Full run excluding that file: **970 passed, 10 failed, 4 skipped, 30 errors**. Appeals tests require `APPEALS_ISOLATED_TEST_DATABASE_URL`; six AI live tests and four Search V2 endpoint cases failed. An isolated Search V2 failure is the existing route result unpacking three walking values when the test stub returns two; the corresponding code was present at starting SHA `de14efaa`.
- Ruff check passed for touched Python files; Ruff format check passed after formatting three files; `git diff --check` passed. Full migration upgrade/downgrade verification and type checks were not run.
- No active service or database was changed. The existing poller’s schema is not compatible with the new cycle-id insert until the cycle migration is applied; therefore a collector replacement is not ready to run yet.

### Proposed activation commands — do not run before owner approval

After the cycle migration has been approved, validated on a disposable PostgreSQL database and applied to the approved active database, preserve the exact old image and replace only the poller:

```sh
docker image tag sha256:461d42f74fc4f136987993d066a44d921d72007bea509d8d6163ac7029462929 just4park-gis-poller:rollback-ed403fe
docker compose build gis-poller
docker compose up -d --no-deps --force-recreate gis-poller
docker compose ps gis-poller
docker inspect just4park-gis-poller-1 --format '{{.Id}} {{.Image}} {{index .Config.Labels "org.opencontainers.image.revision"}} {{index .Config.Labels "com.docker.compose.project"}} {{index .Config.Labels "com.docker.compose.service"}}'
```

Rollback only the poller image if acceptance fails:

```sh
docker image tag just4park-gis-poller:rollback-ed403fe just4park-gis-poller:latest
docker compose up -d --no-deps --force-recreate gis-poller
```

Post-replacement acceptance still requires exactly one collector, correct source revision/database target, preserved snapshot count, three successful scheduled cycles, idempotent retry evidence, and freshness within the expected interval. No replacement was performed.
