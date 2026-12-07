# Pricing and Search V2 Release Validation — 2026-12-07

## Scope and branch state

The local release candidate starts from PR #104's canonical-reconciled code at
`06b38e1795384c002f43028ec3b9ee738b5ed5e5`; it also includes the later
report-only PR head `565314276a957701dbd239202da8ab87822379ea`. Pricing
persistence, the forecast-contract/UI reconciliation, and the database batch
read fix were applied selectively. At owner direction, the local
`integration/canonical-5199` ref was fast-forwarded from the preserved
`0c43d0f3` history to candidate commit `34edef41`; this report-only correction
records that transfer. The remote canonical ref was not changed. No push,
merge commit, or deployment was performed; Claude's source worktree is unchanged.

The local canonical ref started at `0c43d0f366517f2e88211837727d696239492482`
and was fast-forwarded to the assembled candidate; its remote remains
`0459f37caf16b785daf45246cfc889afe9061e60`. The three pre-existing local commits remain:
`7ae85648` (booking overlap constraint), `80785990` (local V4 checkpoint), and
`0c43d0f3` (independent mypy baseline cleanup). The first two are common ancestors
of the original Codex and Claude work. The original pricing branch does not
contain `0c43d0f3`; latest PR #104 at `06b38e17` does.

At final inspection the path named `just4park-canonical-5199` was checked out on
`claude/appeals-procedure-engine` at `d29ac03a`; it was not checked out on the
canonical branch. The canonical ref now contains the assembled candidate while
the original worktree remains on its appeals branch.
The latest search integration PR is #104 at `56531427`, based on remote
canonical `0459f37c` and containing the three local canonical commits through
`0c43d0f3`. Its exact-head CI run `47876344003` passed all five jobs; independent
review remains pending.
The latest Claude prediction branch is `fa5584ce`; its handoff table's
`a57e2578` Claude head and `d29ac03a` canonical checkout label are stale or
misidentified. Exact reconciliation is recorded in
`docs/coordination/codex-integration-response.md`.

The pricing source advanced from reported `562b9c72` to
`a7fc07264e5a24302e4c4228dd09353ee78c49f2` before this review. Contract/UI
reconciliation is in `63a437e06473d838545309d7862ccb9365bf8da9`; the local
candidate also includes the final batch tariff resolver change described below.

| Commit | Change | Reconciliation |
| --- | --- | --- |
| `7ae85648` | Prevent overlapping driver reservations | Shared by local canonical, Codex, and Claude; retain once through canonical history. |
| `80785990` | Record local V4 integration checkpoint | Shared by local canonical, Codex, and Claude; retain once through canonical history. |
| `0c43d0f3` | Clear independent mypy baseline findings | Local canonical and latest PR #104; retain once through the candidate base. |
| `b2cc7cc4` | Search V2 candidate-specific arrival prediction integration | Provisional base; keep current occupancy separate from candidate arrival prediction and tariff calculation. |
| `191027ce` | Claude Phase 0 architecture audit | Retain as review context; it does not add runtime behavior. |
| `03e67da9` | Allow historical forecast readings into Search V2 ranking | Do not transplant: it routes a current occupancy reading through ranking and overlaps the candidate-arrival forecast contract. |
| `0e7b6969` | Recency-weighted historical training and sample-count confidence | Preserve weighted training and bounded data-quality confidence. Add a future-observation exclusion absent from the source commit. Confidence remains distinct from availability probability. |
| `2de7ec93` | Add `GET /{lot_id}/forecast` | Do not transplant: its `availability_probability` is copied from `reading.confidence`, which is not a calibrated probability and is wrong for a live reading with confidence 1.0. It is also a second forecast contract. |
| `ad51713e` | Frontend fetch and map the separate forecast endpoint | Do not transplant until a single forecast contract is agreed; Search V2 already carries per-candidate predictions. |
| `264eed12` | Separate forecast confidence and probability | Fixes the earlier endpoint defect: probability is now null pending calibration and confidence is separate. Review this newer contract before frontend integration. |
| `785094b8` | Add empirical baseline, model registry and shadow evaluation | Useful experimental infrastructure, but in-memory, without a live shadow pipeline, and current data does not meet release criteria. Do not activate in production. |
| `bdaf972c` | Add context-provider verification and Codex handoff | Documents that only the GIS layer is active and other context sources remain disabled. |
| `4bbc9aab` (PR #82) | Forecast integrity and release-gate diagnostics | Prediction service implementation is already present in the provisional base. The only missing reusable artifact was `test_tournament_input_integrity.py`; it is included in this review branch. |

The two forecast paths remain distinct: Search V2 supplies each lot's target
arrival time to `predict_availability_batch`; the direct endpoint reads the
current lot-stat result. Its original probability defect is fixed by
`264eed12`, which returns null pending calibration. No Claude endpoint or
frontend mapping was copied from Claude's direct endpoint. The Search V2 response
and frontend were reconciled to the latest nullable `availability_probability`
contract in the supplemental work below.

## PostgreSQL coverage audit

The report CSV is `tariff-coverage-2026-12-07.csv`. It contains all 145 rows read
from the recovered PostgreSQL database in a transaction verified as
`transaction_read_only = on`. No writes, migrations, fixture resets, or volume
operations were performed against that database.

| Measure | Result |
| --- | ---: |
| Parking lots | 145 |
| Numeric daytime rates | 0 |
| Numeric nighttime rates | 0 |
| Numeric daily maximums | 0 |
| Rows with raw tariff text or notes | 145 |
| Verified calculable rates | 0 |
| Lots missing a numeric or raw tariff field | 0 |
| Lots missing a numeric/verified rate for calculation | 145 |
| `gate_operator_id` populated | 0 |
| Rows matching a broad tariff-policy complexity keyword heuristic | 141 |

The keyword count is a review flag, not a semantic classification. It must not
be reported as 141 proven ambiguous tariffs. All 145 remain unresolved for
calculation because the schema has no verification status, source collection
time, rule structure, or stable operator identity. Numeric tariff columns are
empty even when free-form text contains prices.

### Direct source comparison

The municipality GIS layer identifies `code_achoza=21` as Arlozorov Park & Ride;
the recovered DB row is `tlv_21` with the same source ID and displayed name. The
live GIS response still reports a one-time ILS 24 price. The Ahuzot HaHof
operator page for the matching lot reports ILS 36 for 24 hours.
This is a confirmed source conflict. The operator site also states that the
entrance sign controls and its web information is non-binding, so neither value
can be certified as the final on-site price without sign verification. The CSV
marks this row and includes both source links.

The municipality parking page says Ahuzot tariffs were updated from 2026-08-01.
The municipality finance minutes dated 2026-10-25 also change the resident
discount duration to seven continuous days. Those current policy updates make
the untimestamped GIS text unsuitable as verified pricing input.

## Implementation in this review branch

- Added local-only test database URL checks: loopback host, `_test` database name,
  and dedicated `j4p_test` role are mandatory. Fixture code checks the connected
  database and role, and rejects read-only sessions before any reset operation.
  CI now uses the same dedicated test role.
- Added `parking_tariffs`, a versioned JSONB tariff/evidence table with stable lot
  foreign key, source fingerprint, effective dates, source text, collected and
  verified timestamps, verification state, discount conditions, uniqueness,
  range checks, and lookup index. The repository deduplicates identical imports
  and versions changed evidence under a row lock.
- Search V2 and standalone quotes now use the same persistent tariff resolver.
  It calculates verified flat hourly tariffs with increments that divide an
  hour and resolve to whole agorot, fixed entry fees, explicit free-stay
  thresholds, and supported entry or rolling-24-hour caps. Unsupported
  schedules, discounts, and rule shapes fail closed as unavailable.
- Search V2 gathers candidate stay windows and resolves all tariff records in
  one batched query. The pricing repository test verifies one `parking_tariffs`
  table read for two lot quotes; standalone quotes still use the shared single-
  lot resolver.
- Historical training uses a 14-day exponential half-life and excludes any
  observation later than the training issue time. Sample-count confidence is a
  bounded data-volume quality signal and is never used as availability
  probability.
- Invalid model outputs (booleans, nulls, strings, NaN, infinities, and values
  outside [0, 1]) now abstain as unavailable instead of raising or being served.
- Updated the AI-service response fake to include the required Search V2
  prediction field, and added a database-backed 02:00 scenario with separate
  current occupancy, candidate probabilities, and different verified fixture
  tariffs. Fixture tariffs are synthetic and isolated to tests.

No real tariffs were inserted. The verified operator page and GIS source
conflict prevents safe import without manual confirmation of the authoritative
on-site policy and exact stable ID mapping.

## Integration and release findings

### P0

None identified in this review scope.

### P1

- **Do not release price estimates from existing GIS rows.** The 24-versus-36
  shekel conflict for the same Ahuzot lot is confirmed, and the DB stores no
  source timestamp or verification status. All production prices must remain
  unavailable until rates are verified per stable lot ID.
- **The pricing engine is intentionally incomplete for production tariffs.** It
  supports flat hourly rates with explicit increments that divide an hour and
  resolve to whole agorot, fixed entry fees with validity windows, explicit
  free-stay thresholds, and entry or rolling-24-hour caps. It does not support
  first-hour/additional-hour schedules, tiered charges, day/night transitions,
  weekend/holiday rules, calendar-day caps, eligibility discounts, or tariff
  changes during a stay. Production pricing remains fail-closed; these cases
  must remain unavailable until their rules and DST behavior are implemented
  and tested.

### P2

- The review branch adds a parking-operator table, but it has no populated,
  independently verified GIS-to-operator mapping. All existing `gate_operator_id`
  fields are null, and raw GIS import timestamps are not retained.
- The tariff rule JSONB shape is flexible; ingestion must validate supported
  rule schemas before an operator can mark an entry verified. The current engine
  rejects unsupported keys to prevent silently ignoring terms.
- Frontend hook lint reports three pre-existing cleanup warnings for stale
  request serial refs in `SearchPage.tsx`; they are not errors and did not fail
  the frontend suite.
- The latest Claude forecast schema changes the Search V2 response. This branch
  reconciles the frontend and response types to nullable
  `availability_probability`, with confidence separately represented; the
  assembled canonical candidate still needs contract review and exact-head CI.
- Claude's empirical baseline, model registry, and shadow store are in-memory;
  there is no persisted model or live shadow-evaluation path. Its handoff reports
  five distinct observation days, four weekdays, 34.5% hourly coverage, and no
  calibrated probability model, so it remains experimental.

### P3

- The pricing audit keyword heuristic should be replaced by explicit tariff
  policy labels once official rule structures are collected.
- The online Ahuzot tariff pages disclaim that posted content is informational
  and that entrance signage controls; tariff verification should capture the
  signage check or an operator confirmation with date.

## Test and check evidence

All database-backed tests were run against an isolated, disposable `pgvector`
PostgreSQL 16 container with the dedicated `j4p_test` role, bound to loopback,
and no volume. The recovered database volume was not touched by test code.

The initial full-suite run on the provisional baseline reported 822 passed, 10
skipped, and 6 failed. All six failures were AI-service tests whose mocked Search
V2 payload omitted required `arrival_prediction`; the response fake was fixed,
the AI tool tests passed 28/28, and the final full backend run passed 862 tests
with 10 skips in 264.43 seconds.

On the assembled candidate, final checks passed: `ruff check .`, Ruff format
check (218 files), mypy (119 source files), frontend Vitest (243 tests),
Playwright Search V2 (2 Chromium and 2 Mobile Safari tests), TypeScript
production build, and Alembic clean upgrade/downgrade/re-upgrade with
`alembic check`. ESLint had 0 errors and 3 pre-existing hook warnings in
`SearchPage.tsx`. The latest PR #104 head has passing exact-head CI; this
assembled candidate has not been pushed and has no remote CI run.

### Latest review snapshot

The assembled candidate backend suite, including the batch tariff resolver,
passed **879 tests**, skipped **2** because optional `playwright.sync_api` and
`ultralytics` packages are absent, and deselected **2** live Bedrock tests by
the explicit filter. The focused pricing/tariff/Search V2/AI group passed **61**.
The latest frontend Vitest run passed **243 tests** across 33 files, including
the 10/25/50/75/100% forecast display cases. The focused search-card/compare/page
group now has 62 passing tests. Search V2 Playwright passed **2 Chromium and 2
Mobile Safari tests**. Ruff lint, Ruff format check for 218 files, and mypy for 119
source files passed. TypeScript/Vite build passed. ESLint reported **0 errors
and 3 existing SearchPage ref-cleanup warnings**. Alembic fresh upgrade, check,
one-revision downgrade, re-upgrade and check passed against the disposable
database. No historical database or volume was touched.

PR #104's current remote head is `565314276a957701dbd239202da8ab87822379ea`;
exact-head CI run `47876344003` passed all five jobs. No independent review is
recorded. The pricing and integration candidate has not been pushed, so no
remote CI run validates the assembled candidate. The
repository-wide Hebrew scan found source, test, config, prompt and review-doc
text clean; only the historical `docs/audits/final-release-report.md` contains
Hebrew. Draft PR #100 preserves that original and adds an English report, but
remains unmerged.

The post-migration live-lots check was run only against the disposable local
database. It began with 0 lots and 0 live snapshots, imported 94 lots and 94
snapshots on the first GIS poll, and retained 94 lots while adding 94 snapshots
on the second poll (188 total). The authenticated API response matched the
selected row and the provider's `observed_at`; `fetched_at` remained the later
transport time. Both poll responses reported 0 forecast bins. No live runtime
or historical database was changed.

## Readiness

**REQUEST_CHANGES.** Search V2 forecast integration remains gated in production.
The Search V2/Claude contract and frontend now preserve nullable probability,
zero, separate confidence, reliability, serving mode and limitations. No
validated production model exists. The candidate has an inherited shadow schema
and ledger helper but no verified runtime recording/matching path; Claude's new
baseline, registry and shadow modules remain unintegrated. Pricing remains
unavailable for real lots: **0/145** rates are verified
and calculable, published sources conflict, and the deterministic engine does
not yet support the full published day/night, weekend/holiday, tiered, discount
or tariff-transition rules. Keep an integration candidate local until the
current canonical history is reconciled, independent review and exact-head CI
are complete, and owner approval is given. Do not claim a real parking-price
example or live forecast path from synthetic fixtures.
