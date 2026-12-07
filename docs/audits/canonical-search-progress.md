# Canonical Search V2 progress

Updated: 2026-12-07

## Canonical reconciliation

- Canonical target: `integration/canonical-5199`.
- Preserved checkpoint `b2cc7cc4` and its candidate-specific forecast integration from PR #82.
- After `git fetch origin --prune`, local canonical HEAD was `0c43d0f366517f2e88211837727d696239492482`; remote canonical HEAD was `0459f37caf16b785daf45246cfc889afe9061e60`.
- `git cherry origin/integration/canonical-5199 integration/canonical-5199` identified three patch-unique local commits with no equivalent on the remote target: `7ae85648` prevents overlapping driver reservations; `80785990` records the V4 local execution checkpoint; `0c43d0f3` clears independent mypy baseline findings.
- Prediction integration branch: `codex/prediction-integration-20261207`, based on local canonical HEAD, preserving the three canonical changes and adding the candidate forecast integration. Review PR: [#104](https://github.com/Alon-ds/just4park/pull/104), targeting `integration/canonical-5199`. No automatic merge was performed.
- Pricing work is isolated on `codex/parking-pricing-integration-20261207` at `8d663f29487a4f1eae5c4305730abd02ba8a15c5`. It is not opened as a second PR against the still-stale canonical remote, to avoid duplicating the same canonical-only commits in competing PRs. Pricing contract: `docs/architecture/pricing-api-contract.md`.

## Prediction and frontend

- Candidate-specific driving ETA feeds each candidate's arrival time; current occupancy and future forecast are separate API fields and separate evidence in the UI.
- Primary forecast availability scale and comparison UI are present. The frozen 02:00 scenario retains `AVAILABLE` current occupancy while a 0% forecast remains 0% and is not presented as current status.
- Focused backend forecast/ranking suite: 53 passed.
- Frontend Vitest: 230 passed; TypeScript build succeeded.
- Search V2 Playwright: 4 passed, including the 02:00 0% forecast and comparison flows.
- ESLint: 0 errors and 3 existing SearchPage React ref warnings.
- Context/model readiness: `context_forecast.py` is explicitly offline and experimental. It requires the caller to supply trusted calendar, area, and weather context; no live contextual provider is wired. The repository has no validated production forecast artifact/version, so no external weather or calendar provider was added and production remains gated.
- No production model release approval was added. `PREDICTION_MODE=disabled`, `PREDICTION_RELEASE_GATE_PASSED=false`, and `PREDICTION_MODEL_VERSION` remains unset in the local example configuration. Production gates remain closed pending real model validation.

## Database and pricing

- Database-backed tests ran only against disposable PostgreSQL 16 container `just4park-codex-test-db-20261207` on loopback port 55447. The container has no Docker volume mount; it uses temporary container storage. Test role is non-superuser. No recovered/historical database was modified.
- Full backend suite on the isolated database: 801 passed, 10 skipped. The skipped cases require unavailable optional external credentials/assets; no skipped case was treated as a pass.
- Pricing/Search V2 focused suite: 68 passed. It verifies tariff lookup failure does not remove current occupancy, unknown and 0-agorot prices stay distinct, and verified tariffs are read from PostgreSQL rather than an in-memory registry.
- The first exact-head prediction CI run exposed an AI test fake missing the newly required `arrival_prediction` response field. The fake now includes fail-closed prediction evidence; `tests/ai_service/test_tools.py` passes 28/28.
- Exact-head CI for prediction branch SHA `594144206c2cc17ae3922d17cde5259a6b6e2626`: all five jobs passed (Ruff, mypy, backend, frontend, Search V2 E2E); backend verified 824 passed and 10 skipped. Run: [47865968325](https://github.com/Alon-ds/just4park/actions/runs/47865968325).
- Exact-head CI for pricing branch SHA `8d663f29487a4f1eae5c4305730abd02ba8a15c5` passed. Run: [47864661575](https://github.com/Alon-ds/just4park/actions/runs/47864661575).
- This report-only update changes the prediction branch head after that passing run; the final current SHA is being dispatched through CI before handoff.
- Alembic was validated on a fresh isolated migration database: upgrade to head (20 public tables), `alembic check` (no new operations), downgrade one revision, re-upgrade, and a second clean `alembic check`.
- Inventory audit of the read-only recovered database found 145 public lots; 0 numeric tariff fields and 0 populated operator IDs. All 145 are therefore unknown for verified tariff pricing. The database has no existing `parking_tariffs` table. Read access was transaction read-only; no writes were made.
- Official source check found a conflicting pair for the mapped Arlozorov P+R lot: municipality GIS reports ILS 24 per 24h; Ahuzot HaHof's official listing for lot ID 1 reports ILS 36 per 24h, 15 minutes free, and a resident discount. Effective date and on-site signage were not verified. Thus verified tariffs collected: 0; unknown tariffs: 145. The two source observations were retained only as unverified fixtures in disposable PostgreSQL, not represented as prices.

## New evidence — 2026-12-07 continuation

- Canonical reconciliation remains deliberately unmerged. Local `integration/canonical-5199` is `0c43d0f366517f2e88211837727d696239492482`; fetched `origin/integration/canonical-5199` is `0459f37caf16b785daf45246cfc889afe9061e60`. The local-only patch set remains the reservation-overlap migration/service/tests (`7ae85648`), the V4 checkpoint (`80785990`), and the mypy baseline fix (`0c43d0f3`). The original prediction checkpoint `b2cc7cc4cea50dedda098fa77c023a56b9f79a8c` remains preserved in its worktree. PR #104 remains open against the requested canonical target. The preceding head `2ef9e688102bc4e375904dd721462266ed079c86` failed backend CI in run `47872776408` as described below; the latest code commit will be validated in a fresh exact-head run.
- A new Claude branch was observed at `origin/claude/search-prediction-pricing`, head `fa5584ce42a9c86b618005413da9ae00162fac5`. Its task register assigns model baseline/registry/shadow evaluation to Claude and identifies database-backed registry work as coordinated. The changed-path comparison shows overlap with PR #104 in booking/quote modules, the booking migration, `services/public_lots_service/routes/lots.py`, and seed/demo files. Search UI changes do not overlap. Coordinate those overlapping files through review; do not stack or merge the branches automatically.
- The pricing branch now contains nine dated Ahuzot HaHof source observations in `docs/audits/ahuzot-tariff-observations-2026-12-07.csv`, commit `510ff9113dbfa838b9deacff4c1fb3658b8809db`. Nine operator pages were matched against read-only current inventory rows; eight are exact lot/operator candidates and the Mifal Hapais candidate has an address-number mismatch. All nine entries are explicitly `unverified`, have no effective date, and have not been promoted to the published price API. The operator site says its general information is nonbinding; entrance signage and effective dates remain unverified. The count of verified tariffs remains 0 and unknown inventory remains 145. The nine observations were also inserted via the tariff repository into a fresh disposable PostgreSQL database with `verification_status='unverified'`, `effective_from=NULL`; no writes were made to the live/recovered database. Exact-head CI run `47869804110` passed for this documentation commit.
- The primary database-backed validation remains the dedicated no-volume PostgreSQL 16/pgvector container on loopback port 55447, with the additional tariff evidence database `just4park_tariff_evidence`. Alembic upgrade, one-revision downgrade/re-upgrade, and `alembic check` were successful in disposable databases. The full pricing branch backend suite previously passed 801 with 10 skipped; focused pricing/Search V2 tests passed 68. No historical database was reset or deleted.
- Forecast release checks remain closed: production prediction mode is disabled, the model release gate is false, and there is no validated production model artifact. Claude's new branch reports an experimental empirical baseline/registry/shadow path, but it does not qualify as a validated production model. Candidate-specific ETA in Search V2 must remain distinct from current live occupancy, and forecast availability 0 must remain distinct from `null`.
- Current task statuses: PR #104 prediction integration — open and awaiting independent review; backend exact-head CI failed on run `47872776408` because of the cross-listing approval deadlock described below, now addressed in the next code commit and awaiting CI; pricing infrastructure — implemented on `codex/parking-pricing-integration-20261207`, contract in `docs/architecture/pricing-api-contract.md`, exact-head CI run `47869804110` passed; verified tariff collection — blocked on effective dates/entrance-signage confirmation (0/145 verified, 145/145 unknown); PRs #98 and #101 database change proposals — open and unreviewed, so their proposed changes were not merged. Final request to open a separate pricing PR remains gated on reconciling its shared canonical-only patch ancestry with PR #104.
- Database fixture hardening is now implemented in the prediction branch: before any `drop_all`, fixtures require an exact `JUST4PARK_ALLOW_DESTRUCTIVE_TESTS` match, a database name ending in `_test`, and a connected non-superuser role that owns that database. CI provisions a separate test runner role and applies migrations as that role. The isolated local `just4park_codex_safe_test` database is owned by a non-superuser role; Alembic upgrade and `alembic check` both passed. The frozen 02:00 endpoint scenario plus guard tests passed 7/7, asserting forecast probability `0.0` while current occupancy remains `AVAILABLE`. A broader local focused suite stalled in Docker I/O after the isolated scenario passed; exact-head CI is required to validate the fixture/workflow changes.
- Exact-head CI on the report-only prediction head `71c01280d4698ac7c883ef4ef7c696e0212a0fe7` passed (run `47869958289`). Pricing evidence head `510ff9113dbfa838b9deacff4c1fb3658b8809db` also passed exact-head CI (run `47869804110`). These runs precede the current database-guard change and do not validate it; run `47872384736` is the new exact-head validation for the guard change.
- Run `47872776408` validated the isolated CI database preparation, migrations, lint, typecheck, frontend, and Search V2 browser test, but its backend suite found a real PostgreSQL deadlock in `test_concurrent_approvals_prevent_driver_overlap_across_listings` (829 passed, 1 failed, 10 skipped). The failure involved concurrent pending-to-confirmed status updates for one driver on different listings. A per-driver PostgreSQL transaction advisory lock is now acquired before listing/booking row locks in booking creation, request creation, approval, and cancellation, using one lock order. The existing cross-listing concurrency test exercises this case; the fix awaits a new exact-head CI run. Local reruns are currently blocked by the local Docker engine stalling on `exec` calls; the isolated migration and 02:00 tests had already completed successfully before that stall.
- Pricing calculator examples verified with synthetic test rules: ILS 24/hour at 15-minute increments calculates 600 agorot for 1-15 minutes and 1,200 agorot for 16-30 minutes; a synthetic ILS 36 fixed-entry tariff with a 15-minute free threshold returns 0 through 15 minutes, 3,600 agorot through 24 hours, and unavailable beyond its documented window. These are test examples, not actual lot quotes.
- Pricing API contract documents `POST /v1/pricing/quote`, Search V2 candidate arrival/exit semantics, source/effective-date requirements, nullable totals, and explicit zero-vs-null behavior.

## PR and issue review

- PR #98 is an open draft. It changes the `c91d2e3f4a5b` migration's parent from `db032c178e4d` to `b8d7e4f90123` and adjusts an extraction fixture. The migration-history rewrite needs explicit branch-history review; no CI checks were present at the time of review.
- PR #101 is open and changes pytest asyncio fixture/test loop scope from session to function. No CI checks were present at the time of review.
- PR #93 is conflicting against `main`; verified duration rounding and whole-increment pricing semantics were reused selectively. The branch was not merged or copied wholesale.
- Coordination/task checkpoint is recorded on issue [#59](https://github.com/Alon-ds/just4park/issues/59).

## Task status

| Workstream | Status | Evidence / remaining |
|---|---|---|
| Canonical reconciliation and prediction PR | Review requested | PR #104; exact-head CI passed, independent review pending |
| Candidate ETA, current-vs-future availability, UI scale | Implemented | Focused API, Vitest, build, Playwright results above |
| 02:00 / 0% forecast integration case | Implemented and verified locally | 0% retained separately from current AVAILABLE status |
| Disposable PostgreSQL isolation and database suite | Verified | 801 passed, 10 skipped; isolated migration round-trip clean |
| CODEX-002 tariff infrastructure and contract | Implemented on isolated pricing branch | Commit `8d663f29`; exact-head CI passed; no competing PR until canonical baseline is reconciled |
| Verified operator tariff collection | Blocked on authoritative reconciliation | 0 verified, 145 unknown; official sources conflict and effective terms/signage are unresolved |
| Independent QA and model release gates | Gates intact | Production forecast remains disabled; real-model validation and independent review pending |
| Pricing/prediction failure isolation and end-to-end suite | Pricing failure case verified; prediction case covered in prediction branch | Full cross-branch exact-head CI pending |

## Remaining blockers

1. Independent reviewer must review PR #104 and PR #98's migration ancestry; PR #101's fixture-scope change also needs review.
2. Independent review is still required for PR #104 and the pricing branch before integration.
3. The pricing branch can be opened against the canonical target without duplicated baseline commits after canonical reconciliation is accepted.
4. Official tariffs remain unknown until operator pages, effective dates, eligibility terms, and entrance signage can be reconciled per lot.
5. Production prediction remains gated until a real model is validated and approved.
