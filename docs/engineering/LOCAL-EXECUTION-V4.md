# Just4Park Local Execution Checkpoint V4

Date: 2026-12-07
Canonical checkout: `/Users/alon/Desktop/just4park-canonical-5199`
Branch: `integration/canonical-5199`
Base before this local increment: `0459f37caf16b785daf45246cfc889afe9061e60`
Remote main observed: `c3e817d95c09a4d52de1cb6413e92b5f9e048345`

## Checkpoint scope

- J4P-01 repository and integration audit: REVIEW_REQUIRED. Reused the existing local PR #88 candidate worktree at canonical SHA `0459f37caf16b785daf45246cfc889afe9061e60`; no competing integration branch created. Refreshed GitHub now reports PR #88 at head `c50433fbe2c57e95145cf1c4aa4480fe92269094`, base `182c078032a7225455b67bcdecac143aa8fd21ce`, non-mergeable and not an ancestor of the current canonical candidate. It was not promoted over newer main/PR #96. Current main refresh performed. PR #102 remains draft and unmerged.
- J4P-02 PostgreSQL stability: TESTED with a historical-runtime blocker. Dedicated test container `just4park-local-pg-v31`, isolated test databases, dedicated named volume `just4park-local-v31-pgdata`, host port 55439. 24 workers x 8 transactions preserved 192/192 increments through controlled restart. OOMKilled false; Docker `RestartCount` remained 0 across the explicit controlled restart. The container was then stopped cleanly and its named volume retained. The historical `just4park-recovered-postgres-1` was observed with two additional PostgreSQL backend exits (exit code 2) at 11:33:27 and 11:36:23 UTC, each followed by process termination, recovery/fsync and brief health 503s. Container OOMKilled false, restart count 0, disk had 39 GiB free, host memory pressure reported 30% free, and no `PANIC` or preceding SQL error was present in the captured windows. It recovered without intervention; at final check it was healthy, accepted connections, `pg_is_in_recovery=false`, with 11 activity rows. The triggering backend/condition remains unverified. High shared Docker CPU/I/O activity is temporally correlated, not proven causal. Historical data/volume were not modified.
- J4P-03 migrations: TESTED. Refreshed Alembic graph has one head `7e3a9c5d1b2f`, additive after mergepoint `a4c2e1d8f907`. Clean and legacy PostgreSQL acceptance DBs upgrade to head; both `alembic check` clean; legacy records retained (one listing, availability window, quote, confirmed booking, paid mock payment); rollback/upgrade smoke passed.
- J4P-04 application startup: REVIEW_REQUIRED. Existing frontend 5199 and services 8001-8005 returned health 200 at final check (1.5–4.5s); CV edge 8006 is not running. Existing service containers were not restarted or rebuilt by this task.
- J4P-05 navigation/search compatibility: REVIEW_REQUIRED. Merged PR #95 is present in the local baseline. PR #92 wholesale was not integrated. Its `routes_client.py`, `enrichment.py`, and public-lots enrichment test files are absent from the selected tree; `tests/appeals_service/test_extraction.py` is present and Ruff format check passes. No unjustified casts or ignore directives were added.
- J4P-20 local QA: TESTED with blockers. Full backend pytest `791 passed, 9 skipped`; marketplace suite `98 passed`; concurrency subset `9 passed, 45 deselected`; Ruff check and format pass; changed-source mypy pass; full mypy has 109 existing errors in 16 files. Frontend lint has 0 errors and 3 warnings; app typecheck pass; Vitest `228 passed`; production build pass; Playwright Chromium `70 passed, 5 skipped` and Mobile Safari `70 passed, 5 skipped`. The skipped browser journeys require `E2E_REAL_BACKEND=1`; mocked/offline runs are not live-backend acceptance.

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

Real-backend browser marketplace journey, payment/hold lifecycle, monthly-vs-daily acceptance, restart recovery behavior for active hold, comprehensive cross-user authorization, running CV edge service, reviewer approval, full mypy cleanup, and issue #59 claim/checkpoint coordination remain open. This local journal does not overwrite NEXT-001–NEXT-060.
