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
| #80 | `claude/review-remediation` → `main` | ready, conflicting | Broad integration/remediation; latest reported Frontend and Test checks failed. |
| #79 | `codex/remove-sensitive-ocr-fixture` → `codex/integration-merge-readiness` | draft, mergeable | Stacked on #72; no checks reported. Removes fixture from future trees only; history exposure is a separate question. |
| #78 | `codex/webp-container-validation` → `codex/integration-merge-readiness` | draft, mergeable | Stacked on #72; no checks reported. Must be reviewed with actual decoder behavior and malformed-container tests. |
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

## Pricing CI failure — confirmed facts, root cause still pending reproduction

- Run `47529752986` checked `origin/main` SHA `7f6cb5b5cf04b13312a13911ad403809424d966c`.
- Lint, Typecheck, and Frontend passed. Test failed only at `tests/public_lots_service/test_pricing.py::test_price_quote_uses_server_side_gis_tariff`: assertion expected `body["total_agorot"] == 3750`; observed `0`. Full job result: 582 passed, 1 failed, 10 skipped.
- The request returned HTTP 200. This establishes a wrong quote result, not an API transport failure. The test logs do not establish which input or calculation stage produced zero; root cause is not yet confirmed.
- The 10 skips in that CI run are classified from the full test log: six live AI-tool cases skipped because `ANTHROPIC_API_KEY` was absent; Playwright autofill skipped because `playwright.sync_api` was not installed; two live Bedrock tests skipped because AWS credentials/session were unavailable; YOLO sample skipped because `ultralytics` was not installed. The repository CI allow-list currently permits these skips. A dedicated Playwright CI job is still needed for mandatory browser coverage.
- Local reproduction against a disposable DB, root-cause trace, and regression coverage remain open in NEXT-003 / plan Task 2.

## Current branch reconciliation

The four branch commits after `origin/main` are:

1. `8d62074d` — expose confidence provenance and readiness audit.
2. `ee373320` — gate municipal automation until authorized.
3. `85743fa4` — reject unverified raw GIS totals.
4. `70dc87ba` — update the manual correction API test for user-confirmed provenance.

The branch changes 31 files across appeals, pricing, prediction validation, frontend strings/types, and readiness documentation. It has not been opened as a PR. It overlaps pricing behavior in #55/#57 history and appeals behavior from merged #36 plus the broad #72/#80 branches. Keep this branch isolated until focused PR boundaries are agreed; do not silently merge or cherry-pick the overlapping branches.

## Confirmed, disproven, and unverified initial findings

| Finding | Audit result | Evidence / next check |
| --- | --- | --- |
| Main SHA and pricing CI failure from the supplied snapshot | Confirmed | Main still at `7f6cb5b5`; failed CI log records `0` vs `3750`. |
| Exactly 19 open PRs | Confirmed for this fetch | `gh pr list --state open --limit 100`; list above. |
| PR #78/#79 stacked on #72 | Confirmed | Both target `codex/integration-merge-readiness`; neither has checks reported. |
| #81 mergeable=false | Confirmed as current transient metadata | Current API says conflicting and no checks; previous review also found behavioral gaps. |
| #72 mergeable=false | Confirmed as current transient metadata | Current API says conflicting; no merge or rebase attempted. |
| Pricing root cause | Unverified | Must reproduce and inspect fixture, effective tariff source, billing unit, time span, and route path on an isolated DB. |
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
| `rg -n -P '[\\x{0590}-\\x{05FF}]' --glob '!frontend/node_modules/**' --glob '!**/.venv/**' --glob '!**/.git/**' .` | No Hebrew code points found in the scanned repository tree. |

## Next actions

1. Complete NEXT-002 exact-head review of #54 without overwriting its owner branch.
2. Reproduce pricing failure from current `main` in isolated PostgreSQL; do not change expected values before tracing source behavior.
3. Reconcile #53/#55/#57/#64 and the current pricing changes; separate changes by canonical behavior and branch ownership.
4. Audit appeals execution path and security only after refreshing issue #59 claims, then claim the relevant NEXT task before edits.

No merge, rebase, force-push, deployment, AWS resource operation, paid provider call, or historical data mutation was performed.
