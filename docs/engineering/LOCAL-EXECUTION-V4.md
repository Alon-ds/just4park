# Just4Park Local Execution Checkpoint V4

Date: 2026-12-07
Canonical checkout: `/Users/alon/Desktop/just4park-canonical-5199`
Branch: `integration/canonical-5199`
Base before this local increment: `0459f37caf16b785daf45246cfc889afe9061e60`
Remote main observed: `c3e817d95c09a4d52de1cb6413e92b5f9e048345`

## Checkpoint scope

- J4P-01 repository and integration audit: REVIEW_REQUIRED. Reused the existing local PR #88 candidate worktree at canonical SHA `0459f37caf16b785daf45246cfc889afe9061e60`; no competing integration branch created. Refreshed GitHub now reports PR #88 at head `c50433fbe2c57e95145cf1c4aa4480fe92269094`, base `182c078032a7225455b67bcdecac143aa8fd21ce`, non-mergeable and not an ancestor of the current canonical candidate. It was not promoted over newer main/PR #96. Current main refresh performed. PR #102 remains draft and unmerged.
- J4P-02 PostgreSQL stability: TESTED for the isolated database; historical incident diagnosis remains BLOCKED on missing evidence. Dedicated test container `just4park-local-pg-v31` uses `just4park-local-v31-pgdata` on host port 55439. PostgreSQL 16.16, `vector 0.8.7`, and `btree_gist 1.7` were verified. A 12-client/4-worker pgbench workload committed 120/120 increments; value 120 persisted across controlled restart. Memory was 20.77 MiB before, 26.05 MiB during, and 19.64 MiB after; OOMKilled false and restart count 0. The historical `just4park-recovered-postgres-1` is currently healthy and accepting SQL, but the recorded exit-code-2 backend failures have no confirmed cause: no OOM, restart, preceding SQL error, or PANIC evidence was found. The `just4park_test` disposable DB was found stamped `a4c2e1d8f907` with only two public tables and no `bookings` table, so it was left untouched. The actual historical database uses `f1e2d3c4b5a6`, not the previously reported `a4c2e1d8f907`. Historical data/volume were not modified.
- J4P-03 migrations: TESTED. Refreshed Alembic graph has one head `7e3a9c5d1b2f`, additive after mergepoint `a4c2e1d8f907`. A fresh dedicated database upgraded from empty and passed `alembic check`. A second database upgraded to `a4c2e1d8f907`, received synthetic user/listing/confirmed-booking rows, then upgraded to head; all seeded rows remained, `held` and `expired` enum values were present, both listing and driver exclusion constraints existed, and `alembic check` was clean. The historical DB was only read.
- J4P-04 application startup: TESTED with a runtime-version caveat. Frontend 5199 and `/health` on services 8001-8006 all returned HTTP 200; services 8001-8005 also reported `db=up`. CV edge was restored by starting its existing container only. Its internal and host health checks returned 200. The existing runtime containers' main-module hashes differ from this checkout, and image labels do not identify a source commit. A separate five-service backend was started on ports 18101-18105 against a dedicated migrated DB; every health check returned 200 with `db=up`.
- J4P-05 navigation/search compatibility: REVIEW_REQUIRED. Merged PR #95 is present in the local baseline. PR #92 wholesale was not integrated. Its `routes_client.py`, `enrichment.py`, and public-lots enrichment test files are absent from the selected tree; `tests/appeals_service/test_extraction.py` is present and Ruff format check passes. No unjustified casts or ignore directives were added.
- J4P-20 local QA: TESTED with remaining blockers. On the final source tree: backend pytest `791 passed, 9 skipped, 17 warnings`; Ruff check and format passed; CI-standard mypy passed in 112 source files; frontend ESLint had 0 errors and 3 warnings, TypeScript passed, Vitest `228 passed`, and production build passed. Full Playwright across Chromium and Mobile Safari passed `152/152`; 12 journeys used the real isolated backend, and 140 were offline/mocked browser cases. Broad test-inclusive mypy has 68 baseline errors in active pricing/search files; details are in `MYPY-TRIAGE-V402.md`.

## Local implementation

- Added PostgreSQL driver-wide no-overlap constraint for held/confirmed/in_use booking intervals.
- Expanded listing no-overlap constraint to include active holds.
- Added service conflict checks and explicit 409 mapping for driver conflicts.
- Updated quote availability to treat held reservations as active.
- Adjusted demo seed booking actors/dates so seeded demo bookings do not overlap for the same driver.
- Added concurrent-approval and direct database constraint regression tests.
- Added migration `7e3a9c5d1b2f_prevent_driver_booking_overlap.py`.

Production marketplace activation remains disabled. No real payment, push, merge or deployment occurred.

## Remaining acceptance

Monthly-vs-daily acceptance, active-hold restart recovery, comprehensive cross-user authorization, exact-source rebuild of existing runtime containers, historical PostgreSQL crash cause, remaining pricing/search mypy findings, independent review, and issue #59 coordination remain open. This local journal does not overwrite NEXT-001–NEXT-060.

## V4 execution checkpoint 002

- Full Playwright ran 152 tests across Chromium and Mobile Safari: 12 real-backend journeys passed (6 per project) and 140 offline/mocked browser tests passed. The isolated DB contains 27 synthetic E2E users, 12 availability windows, 3 confirmed/paid simulated bookings and 3 cancelled/refunded simulated bookings. SQL verification confirmed all six booking intervals fit their matching listing availability windows. No historical records were in the browser request path.
- Backend tests were run with a blank `ANTHROPIC_API_KEY`; six live-model tests skipped as CI allows. A run that inherited the local environment attempted the live tests and failed with 401 Invalid bearer token; no code change was made for that credential failure.
- CI-standard mypy is clean. Broad `services/ tests/` mypy reduced from 109 baseline errors to 68, all remaining in two untouched files owned/overlapped by current pricing/search work. Forty-one independent test typing findings were fixed without casts or ignore directives; focused verification passed 214 tests with 6 expected live Anthropic skips.
- The existing frontend service at 5199 is served from this checkout's `frontend/` directory. No source change was made to frontend SearchPage or pricing paths.
- At final health check, 5199 and service health endpoints 8001-8006 returned HTTP 200. Historical PostgreSQL remained healthy; the isolated PostgreSQL remained running with `OOMKilled=false` and restart count 0. Its last observed memory was 328.3 MiB / 512 MiB after database and browser acceptance; its named volume was retained.
- Existing service image IDs are recorded by Docker inspect; their application `main.py` hashes do not match the selected source tree, and the images contain no source revision label. The five temporary real-backend services used by Playwright were started from this checkout, connected only to the dedicated V4 E2E database, and shut down cleanly after the run.
