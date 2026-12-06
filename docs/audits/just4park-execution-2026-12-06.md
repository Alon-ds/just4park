# Just4Park Repository Reconciliation — 2026-12-06

## Scope and evidence

Read `AGENTS.md`, `origin/main:docs/engineering/WORKFLOW.md`, `origin/main:docs/engineering/BACKLOG.md`, issue #59, the open-PR inventory, relevant PR details, and CI run 47529752986. Fetched `origin` without resetting, rebasing, cleaning, or changing any other worktree.

Audit workspace: `/private/tmp/just4park-appeals-cloud-readiness`
Branch: `codex/appeals-cloud-readiness`
HEAD: `70dc87baf2dda0402bb40ce4f252f4f463ff4a80`
Base: `origin/main` at `7f6cb5b5cf04b13312a13911ad403809424d966c`
Branch divergence: 0 behind / 4 ahead. Working tree was clean before this audit document and the new plan were added.

## Repository and worktree state

- `origin/main` is still `7f6cb5b5cf04b13312a13911ad403809424d966c`.
- The original `/Users/alon/Desktop/just4park` checkout is at `42f799188325c6f4f45bed7bf4d238bd6cca89a7`, one commit ahead and 67 commits behind `origin/main`, with uncommitted files and nested worktree gitlink modifications. It was not used or changed.
- Git reports 42 registered worktrees: 18 accessible and 24 missing/prunable at their recorded paths. Seven accessible worktrees are dirty, including the original checkout, this audit worktree, the forecast-journey worktree, two PR #81 review worktrees, the PR #72 integration recovery worktree, and the prediction audit worktree.
- The PR #72 recovery worktree contains unresolved `UU` changes in `frontend/src/pages/SearchPage.tsx` and `SearchPage.test.tsx` plus many staged changes. It was left untouched.
- Other dirty review worktrees contain generated files (`frontend/node_modules`, screenshots, or a Playwright last-run file). They were left untouched.
- Issue #59 had historical NEXT-001 repository-reconciliation evidence. A fresh Codex claim for NEXT-001 was posted at [issue comment 7457423369](https://github.com/Alon-ds/just4park/issues/59#issuecomment-7457423369).

## Open PR inventory

The current remote has 19 open PRs. These are the observed head/base and mergeability states; mergeability can change asynchronously.

| PR | Head → base | State | Relationship / observation |
| --- | --- | --- | --- |
| #82 | `codex/arrival-forecast-integration` → `codex/review-remediation` | draft, mergeable | Stacked forecast work; do not infer readiness from mergeability. |
| #81 | `claude/frontend-release-hardening` → `codex/review-remediation` | ready, conflicting | No PR checks reported; prior review had required changes. |
| #80 | `claude/review-remediation` → `main` | ready, conflicting | Broad integration/remediation; Test failed when a migration attempted to drop missing `listings.spot_size`; frontend unit tests passed (189/189) but Vite build failed because `poolOptions` was not accepted by the installed Vite config type. |
| #79 | `codex/remove-sensitive-ocr-fixture` → `codex/integration-merge-readiness` | draft, mergeable | Stacked on #72; no checks reported. Removes fixture from future trees only; history exposure is a separate question. |
| #78 | `codex/webp-container-validation` → `codex/integration-merge-readiness` | draft, mergeable | Stacked on #72; no checks reported. Container/chunk validation must still be distinguished from full decoder validation. |
| #77 | `claude/fix-vitest-localstorage` → `codex/integration-merge-readiness` | ready, mergeable | Stacked on #72. |
| #76 | `codex/acceptance-responsive-overflow` → `codex/integration-merge-readiness` | draft, mergeable | Stacked on #72. |
| #75 | `codex/research-tournament` → `codex/integration-merge-readiness` | draft, mergeable | Stacked on #72; forecast research only. |
| #73 | `codex/chatgpt-availability-typecheck-fix` → `main` | draft, conflicting | Explicitly marked CI-only / do not merge. |
| #72 | `codex/integration-merge-readiness` → `main` | draft, conflicting | Large integration branch; exact reported head `dbfe5f0914c99f04e365c8d364efa6edeeb2c2ab`; unresolved worktree conflict evidence remains local. |
| #71 | `codex/booking-requests-phase2` → `main` | draft, mergeable | Separate booking workflow. |
| #70 | `claude/ui-sprint-phase1` → `main` | ready, conflicting | Broad UI and backend integration. |
| #67 | `codex/pr63-findings` → `worktree-claude+pr1-smart-search-ui` | ready, conflicting | Stacked on #63; ownership and migration overlap must be reconciled. |
| #65 | `audit/production-readiness-2026-12` → `main` | draft, mergeable | Exact head `b5a4f66de416057acbdb950f39f20f1b15adaebd`; historical CI checks passed, live Anthropic evaluation skipped. |
| #63 | `worktree-claude+pr1-smart-search-ui` → `main` | ready, conflicting | Search/personalization UI and backend contracts. |
| #62 | `codex/advanced-prediction-research-v2` → `main` | ready, conflicting | Prediction research branch; not production forecast approval. |
| #56 | `codex/smart-parking-ranking-v2` → `main` | ready, conflicting | Search/ranking base for integration work. |
| #55 | `codex/pricing-api-fixes` → `codex/pricing-api` | ready, conflicting | Stacked on #53, which is already merged; no checks reported on current branch. |
| #54 | `fix/geolocation-origin-fallback` → `main` | ready, conflicting | NEXT-002; current head must be reviewed and checked against the latest commit, not historical green evidence. |

## Pricing CI failure — reproduced and traced

- Run `47529752986` checked `origin/main` SHA `7f6cb5b5cf04b13312a13911ad403809424d966c`.
- Lint, Typecheck, and Frontend passed. Test failed only at `tests/public_lots_service/test_pricing.py::test_price_quote_uses_server_side_gis_tariff`: assertion expected `body["total_agorot"] == 3750`; observed `0`. Full job result: 582 passed, 1 failed, 10 skipped.
- Reproduced on `origin/main` with the isolated PostgreSQL container `just4park-pricing-repro-db` at `127.0.0.1:55437`: the exact failing test consistently returns HTTP 200 and fails at the `3750` assertion with actual `0`.
- The fixture inserts `tariff_day=12.5` and the shared `add_lot` helper also supplies `tariff_night=10.0`. It supplies no tariff source text, currency, billing unit, billing increment, or verified procedure. The request spans 165 minutes from Friday 22:30 to Saturday 01:15 (+02:00); the expected `3750` is `12.5 ILS × 3 rounded billed hours`, applying the day value across the whole overnight stay and ignoring the fixture's night value.
- On `origin/main`, the route constructs an `hourly_agorot` tariff from the raw `tariff_day` number and sets `verified=True` merely because the number is present, but does not pass currency, billing unit, or increment. `calculate_price()` then returns `unavailable` with `total_agorot=None` because `_has_exact_evidence()` fails. The route converts this `None` to numeric zero with `calculation.total_agorot or 0`; that zero is the observed API value. This is the confirmed root cause of the failing assertion and a response-contract defect.
- The expected `3750` is not justified by this fixture or verified tariff metadata. A correct API response for this input is `calculation_status="unavailable"`, `total_agorot=null`, no line items, and an explicit reason. Changing only the assertion would leave the API falsely representing an unknown price as zero. The existing branch fix in commit `85743fa4` makes raw GIS rates unverified, preserves nullable totals/reasons in the API contract, and updates the frontend to display unavailable rather than a numeric amount.
- The route on `origin/main` also bypasses the merged tariff registry. PR #64's registry has example-style IDs `LOT_1`/`LOT_2`/`LOT_3`, descriptive provenance without a source URL, and open-ended validity; its `lookup()` is not used by `/v1/pricing/quote`. No production tariff can currently be called verified from this integration. Do not wire these entries in as authoritative without source validation.
- Official municipal GIS layer metadata defines `taarif_yom` as a string field with a day-tariff label, and live records contain free-form rules such as per-minute billing, time windows, daily caps, and closure text. This corroborates why a synthetic bare number is insufficient to establish an hourly amount. Sources: `https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2____test/MapServer/layers` and `https://gisn.tel-aviv.gov.il/GisOpenData/service.asmx/GetLayer?layerCode=970&layerWhere=&projection=&xmax=&xmin=&ymax=&ymin=`.
- The test's dates cross midnight and Friday/Saturday, so `spans_weekend=True` is consistent with the date interval; however, the assertion does not validate a night/day rate transition or Shabbat policy. No free-parking classification exists in this fixture. The API must not infer free parking from absent/zero tariff data.
- The 10 skips in that CI run are classified from the full test log: six live AI-tool cases skipped because `ANTHROPIC_API_KEY` was absent; Playwright autofill skipped because `playwright.sync_api` was not installed; two live Bedrock tests skipped because AWS credentials/session were unavailable; YOLO sample skipped because `ultralytics` was not installed. The repository CI allow-list currently permits these skips. A dedicated Playwright CI job is still needed for mandatory browser coverage.
- Current branch regression coverage checks a raw GIS value with and without a usable amount, asserts nullable/unavailable API behavior and no fabricated line items, and retains pure calculator tests with explicit verified units. The complete pricing test module passes against the same disposable PostgreSQL database.
- Full current-branch baseline: `pytest --tb=short -q -rs --junitxml=...` completed with 588 passed, 10 skipped, 0 failed in 120.41s. Local skip reasons were six absent Anthropic-key live cases, missing Playwright package, missing optional `tmp/ocr-test/parking_ticket.png` and `.pdf` fixtures (the documents were not opened or copied), and missing `ultralytics`.
- The repository's `ci_verify_junit` command returned exit 0 and explicitly listed all 10 cases as `DEFERRED (not passed; require separate integration evidence)`. They are not counted among the 588 passes. Live Bedrock verification remains unproven locally.
- On the dedicated disposable DB, `alembic upgrade head` completed and `alembic check` reported `No new upgrade operations detected.`

## Current branch reconciliation

The four application commits after `origin/main` are:

1. `8d62074d` — expose confidence provenance and readiness audit.
2. `ee373320` — gate municipal automation until authorized.
3. `85743fa4` — reject unverified raw GIS totals.
4. `70dc87ba` — update the manual correction API test for user-confirmed provenance.

Audit documentation was added in `4c3daee6`; this is not an application change. The branch has no PR yet.

The branch changes 31 files across appeals, pricing, prediction validation, frontend strings/types, and readiness documentation. It has not been opened as a PR. It overlaps pricing behavior in #55/#57 history and appeals behavior from merged #36 plus the broad #72/#80 branches. Keep this branch isolated until focused PR boundaries are agreed; do not silently merge or cherry-pick the overlapping branches.

## Pricing and search PR dependency reconciliation

- PR #53 (`ef7651f0`) merged to main as `05b1aa90`; it added conservative pricing behavior to lot search and the shared pricing calculator.
- PR #55 (`86d0ac9e`) remains open with base `codex/pricing-api`, current mergeability `CONFLICTING`, and no checks reported. Its commit is based on older `272e5868`, not the merged #53 head `ef7651f0`; it changes pricing service, lot search, frontend pricing contract, and pricing tests. It must be ported/reconciled after inspection, not merged as a straightforward child of #53.
- PR #57 (`bdeb5b73`) merged to main as `4444f176`; it adds a separate `/v1/pricing/quote` API and frontend UI. Its earlier `tariff_source` test failure was resolved before merge. The main-line failure after #64 is in this API route.
- PR #64 (`590dd1cb`) merged as `7f6cb5b5`; it adds the tariff registry but does not connect the registry to the quote route. Its sample entries lack source URLs and have no expiry, so repository code and tests alone do not establish them as authoritative real-world tariff data.
- PR #58 (`c1a7eaf5`) merged into the still-open #56 branch as `7530316b`; it is not a merge into `main`. PR #56 head `7530316b` has 8 commits ahead / 21 behind main and is `CONFLICTING`.
- PR #72 head `dbfe5f09` has 114 commits ahead / 21 behind main and is `CONFLICTING`. PR #56 and #72 are not ancestor-related; their base-relative diffs overlap in 12 paths (including `SearchPage.tsx`, `routes/lots.py`, navigation/ranking services, and search contracts). The exact implementation overlap and branch-owner changes must be reconciled before integration.
- PRs #78 and #79 target #72's branch, not `main`; neither reports checks. Their apparent mergeability means only that their heads can combine with the current base, not that the base itself or the PR changes passed CI.

## Confirmed, disproven, and unverified initial findings

| Finding | Audit result | Evidence / next check |
| --- | --- | --- |
| Main SHA and pricing CI failure from the supplied snapshot | Confirmed | Main still at `7f6cb5b5`; failed CI log records `0` vs `3750`. |
| Exactly 19 open PRs | Confirmed for this fetch | `gh pr list --state open --limit 100`; list above. |
| PR #78/#79 stacked on #72 | Confirmed | Both target `codex/integration-merge-readiness`; neither has checks reported. |
| #81 mergeable=false | Confirmed as current transient metadata | Current API says conflicting and no checks; previous review also found behavioral gaps. |
| #72 mergeable=false | Confirmed as current transient metadata | Current API says conflicting; no merge or rebase attempted. |
| Pricing root cause | Confirmed | Disposable-DB reproduction and route/calculator trace above. |
| Sensitive OCR document exists in Git history | Unverified in this task | #79 removes it from future tree only; history scan/incident decision is separate and must avoid outputting document content. |
| Browser autofill is production-ready | Not established | Main CI allows its test to skip; synthetic end-to-end and ownership tests remain outstanding. |
| Live Bedrock extraction is working now | Not established | CI skip is credential/session evidence only; live provider call was not attempted. |

## Commands and results

| Command / evidence | Result |
| --- | --- |
| `git fetch origin` | Completed; no local branch or worktree reset. |
| `git status -sb`, `git rev-parse HEAD`, `git rev-list --left-right --count origin/main...HEAD` | Branch `codex/appeals-cloud-readiness`, HEAD `70dc87ba`, `0 4`. |
| `git worktree list --porcelain` + read-only status checks | 42 registered; 18 accessible; 24 missing/prunable; 7 accessible dirty. |
| `gh pr list --state open --limit 100` | 19 open PRs. |
| `gh run view 47529752986 --log-failed` | Confirmed pricing assertion and skip reasons above. |
| `gh pr checks 55,65,72,78,79,80,81` | #55/#78/#79/#81 had no checks reported; #65 historical checks passed except live Anthropic skipped; #72 checks listed as passing; #80 Frontend and Test failed. |
| Focused pricing test on clean `origin/main` worktree against disposable DB | Reproduced: 1 failed, `0` vs `3750`, in 0.49s. |
| Same disposable DB, branch `codex/appeals-cloud-readiness`: `pytest -q tests/public_lots_service/test_pricing.py` | 8 passed in 0.51s. |
| `TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55437/just4park_test pytest -q tests/public_lots_service` on `codex/appeals-cloud-readiness` | 127 passed in 23.25s. |
| Full pytest suite on `codex/appeals-cloud-readiness` with JUnit output | 588 passed, 10 skipped, 0 failed in 120.41s. |
| `scripts.ci_verify_junit` against that JUnit report | Exit 0; enumerated 10 cases as deferred, not passed. |
| `alembic upgrade head` and `alembic check` on disposable PostgreSQL | Upgrade passed; no new operations detected. |
| `mypy services/ --ignore-missing-imports` | Success: no issues found in 107 source files. |
| `ruff check .` and `ruff format --check services tests alembic scripts lambda` | Passed; 193 files already formatted. |
| `rg -n -P '[\\x{0590}-\\x{05FF}]' --glob '!frontend/node_modules/**' --glob '!**/.venv/**' --glob '!**/.git/**' .` | No Hebrew code points found in the scanned repository tree. |

## Next actions

1. Complete NEXT-002 exact-head review of #54 without overwriting its owner branch.
2. Keep verified tariffs unavailable until registry sources, lot IDs, effective dates, units, billing increments, night/weekend rules, and quote endpoint integration are verified.
3. Preserve #55 as an unresolved conflicting stack; do not merge it into current pricing behavior without fresh checks and a focused reconciliation.
4. PR #58 is merged into the #56 branch; #56 and #72 are independent/conflicting branches with 12 overlapping implementation paths. Resolve exact diffs and ownership before any integration.
5. Audit appeals execution path and security only after refreshing issue #59 claims, then claim the relevant NEXT task before edits.

No merge, rebase, force-push, deployment, AWS resource operation, paid provider call, or historical data mutation was performed.
