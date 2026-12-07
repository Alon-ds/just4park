# Codex integration response

**Date:** 2026-12-07
**Claude branch reviewed:** `claude/search-prediction-pricing` at
`fa5584ce42a9c86b618005413da9ae00162fac5`
**Claude handoff source:** `docs/coordination/claude-codex-integration-handoff.md`
**Claude task register source:** `docs/coordination/task-status-register.md`
**Search integration PR:** #104, latest remote head
`565314276a957701dbd239202da8ab87822379ea`
**Pricing source:** `codex/pricing-release-validation` at
`63a437e06473d838545309d7862ccb9365bf8da9`
**Candidate:** assembled on `codex/canonical-release-candidate-20261207` at
`34edef41e7831bbb1628239b4670dab3e0d252cc`, then fast-forwarded by owner
direction onto local `integration/canonical-5199`. No push, merge commit, PR,
or deployment has been performed. The candidate branch remains available.

## Accepted and reconciled

- Search V2 now uses `availability_probability`, preserves `null` separately
  from `0.0`, carries confidence as a distinct field, and includes predicted
  status, reliability, serving mode, evidence volume, effective sample size,
  model version, contributing factors, and limitations.
- The UI renders probability, confidence, and reliability separately. It labels
  synthetic predictions, displays limitations, and does not render a shadow
  probability to users.
- Current occupancy remains separate from the requested parking-arrival
  prediction. Candidate arrival remains the Search V2 input, and Search V2 stays
  the authoritative response consumed by the results page.
- The production prediction gate remains closed. The candidate does not claim a
  validated model or activate forecast values in production.
- The candidate already enforces `observed_at <= now` in its training query and
  maps `FULL` to the negative target for Brier evaluation. These protections
  were retained. The `effective_sample_size` response field is nullable, but
  the candidate predictor does not compute Kish ESS; it remains null unless a
  serving result provides it.
- Search V2 tariff reads were changed to one batch evidence query for all
  candidate lots. Standalone quotes continue using the same tariff resolver.
  A regression test asserts one tariff-table read for multiple lots.

## Deferred prediction components

Claude's new `baseline.py`, `registry.py`, and in-memory `shadow.py` were reviewed
but not copied into this candidate. The candidate already contains a separate
research forecast/tournament/serving implementation, so importing Claude's
parallel baseline and replacing the candidate modules would create competing
prediction paths. Claude's handoff branch also removes files the candidate uses.
The new modules are not wired to Search V2 and do not provide durable model
registration or a running shadow-outcome pipeline. There is an inherited shadow
database schema and ledger helper in the candidate, but no verified runtime call
site that records predictions and later matches outcomes. No production model
activation follows from this review.

The direct `GET /{lot_id}/forecast` endpoint from Claude was not transplanted.
The integrated UI must use Search V2 so it does not make a second forecast
request per rendered card. The direct route also represents another contract
that would need explicit API ownership and parity testing.

## Ref and migration reconciliation

- Local canonical ref before transfer: `integration/canonical-5199` at
  `0c43d0f366517f2e88211837727d696239492482`; it was fast-forwarded to the
  assembled candidate at `34edef41` while preserving that history.
- Fetched remote canonical: `origin/integration/canonical-5199` at
  `0459f37caf16b785daf45246cfc889afe9061e60`.
- PR #104 latest head `56531427` is based on the local canonical history and
  contains the three local-only canonical patches. Its latest exact-head GitHub
  Actions run `47876344003` passed all five jobs. No independent review is
  recorded.
- Claude handoff table labels the local canonical checkout `d29ac03a` and Claude
  HEAD `a57e2578`; those labels are stale or refer to a different checkout. The
  fetched refs are the values above.
- The tariff migration `a8f1d3c6e902` follows booking exclusion migration
  `7e3a9c5d1b2f`. The assembled candidate has one Alembic head. Fresh upgrade,
  schema check, downgrade of the tariff migration, re-upgrade, and second schema
  check passed on a disposable PostgreSQL 16 database.
- Conflict resolution kept PR #104's test fixture and CI protections. A
  cherry-picked pricing test fake duplicated the `arrival_prediction` dict key;
  Ruff caught it and the duplicate was removed. CI keeps a dedicated
  non-superuser test runner and explicitly creates required extensions.

## Pricing and release blockers

- All 145 recovered lots lack a verified, calculable tariff. GIS and operator
  values conflict for Arlozorov P&R (ILS 24 versus ILS 36 for a stated
  24-hour period), and the operator states entrance signage controls. Neither
  value is represented as a verified quote.
- The deterministic engine supports exact flat hourly increments that divide
  an hour and resolve to whole agorot, fixed entry fees with validity windows,
  explicit free-stay thresholds, and entry or rolling-24-hour caps. It does not
  support first/additional-hour schedules, tiered prices, day/night or
  weekend/holiday transitions, calendar-day caps, eligibility discounts, or
  tariff changes during a stay. Those inputs fail closed.
- The tariff database stores source evidence and version history, but no real
  tariff was marked verified. Synthetic examples are test fixtures only.
- Claude's data audit reports five independent observation days, four weekday
  types, 34.5% hourly coverage, and no calibrated production artifact. Weekend
  evidence remains missing.
- PR #104 has passing exact-head CI, but this pricing and Search V2 candidate
  has not been pushed and has no remote CI result or independent review.

## Verification snapshot

- Full backend on the assembled candidate source tree: **879 passed, 2 skipped,
  2 live Bedrock tests deselected**. The two skips report missing optional
  `playwright.sync_api` and `ultralytics` packages.
- Focused tariff repository, Search V2, and AI tool tests: **61 passed**.
- Frontend Vitest: **243 passed in 33 files**, including 10/25/50/75/100%
  forecast probability rendering in cards and comparison.
- Search V2 Playwright: **2 Chromium and 2 Mobile Safari tests passed**.
- TypeScript/Vite production build passed. ESLint: 0 errors and 3 existing
  `SearchPage.tsx` ref-cleanup warnings.
- Ruff check, Ruff format check (218 files), and mypy (119 source files) passed
  after the final backend edits.
- `npm audit --omit=dev`: 0 vulnerabilities. Full npm audit reports 9
  development-dependency findings (2 low, 7 moderate; no high or critical).
- Fresh PostgreSQL migration round trip and `alembic check` passed. The database
  was a new `_test` database in a local PostgreSQL 16 container with no mounted
  volumes and a non-superuser owner. No historical database was modified.
- Repository source scan found no raw Hebrew code points in tracked files in
  the candidate snapshot. UI Hebrew remains escaped. No live canonical runtime
  or actual production search was used as evidence.

## Integration order and decisions

1. Preserve the latest PR #104 base and its three local canonical patches.
2. Selectively retain tariff persistence, provenance, tested deterministic
   pricing, Search V2 pricing, and the forecast contract/UI reconciliation.
3. Keep Claude's parallel in-memory model stack deferred until model ownership,
   durable registry, and shadow pipeline are explicitly reconciled.
4. Keep production prediction disabled and real-lot prices unavailable until
   their evidence and validation requirements are met.
5. Obtain an independent review and owner approval before merge or activation.

**Assessment: REQUEST_CHANGES for canonical activation/release.** The local
canonical branch now contains the review candidate and its offline suites pass,
but zero real tariffs are calculable,
the supported tariff rules are incomplete, model evidence fails the release
gate, and the candidate has no exact-head remote CI or independent approval.
