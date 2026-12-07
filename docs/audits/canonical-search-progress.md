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
