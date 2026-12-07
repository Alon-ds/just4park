# Just4Park integration release handoff

December 4, 2026

## Decisions

| Scope | Decision | Evidence or prerequisite |
| --- | --- | --- |
| Local development | GO | Standalone Python and frontend checks, fixture browser journeys, and a disposable PostgreSQL database in CI support continued development. |
| Integrated local acceptance | CONDITIONAL GO | Start a disposable Compose environment and run the real-backend and authenticated browser journeys below. |
| AWS staging | NO-GO | Independent review, integrated acceptance, and effective branch protection evidence are outstanding. Staging and its cost require owner approval. |
| Production | NO-GO | Complete integrated acceptance, the security and privacy review, and release approval. Operator tariffs, provider activation and forecast acceptance have individual evidence requirements. |

The product remains a React SPA behind nginx and six FastAPI services sharing
PostgreSQL, with a separate edge vehicle-counting process and optional external
providers. CI verifies the integration candidate and runs baseline PostgreSQL
and migration checks. Real Chromium autofill and YOLO have independent workflow
jobs. The deployment workflow targets the exact tested main-branch commit.
No deployment was dispatched.

## Evidence and outstanding acceptance

| Work | Status | Scope |
| --- | --- | --- |
| M-001 through M-005 | REVIEW_REQUIRED | Starting integration revision `0af28cd2`. Retrieved open PRs, workflow evidence, repo skills, and the coordination issue. The availability containment and decimal persistence equivalence passed CI. Untracked the two agent worktree gitlinks without changing the live worktrees. [PR reconciliation](pr-reconciliation-2026-12-04.md) |
| M-006 through M-009, M-011 | REVIEW_REQUIRED | Lifecycle-safe retries, explicit expiration, one migration lineage, and shared booking/availability lock order. PostgreSQL tests cover replay, cancelled legacy keys, expiration/approval races, and the existing availability guard. Legacy raw keys with reserved prefixes are ambiguous without reliable provenance. |
| M-010, M-012 | REVIEW_REQUIRED | Kept the current rental policy and PostgreSQL personalization tests. Production inventory eligibility and commercial operating rights still need review. |
| M-013 through M-018 | REVIEW_REQUIRED | Public quotes and Search V2 share a calculator for an explicit stay. The AI uses Search V2 and forwards the total budget in agorot. Unknown prices appear only through an explicit opt-in. The verified operator registry is empty pending source and identity evidence. |
| M-019 through M-024 | REVIEW_REQUIRED | Verified search and time regressions, unavailable routes, and existing ranking. Shared multi-replica provider admission and live routing acceptance remain open. |
| M-025 through M-034 | REVIEW_REQUIRED | Recovered route loading, render recovery, visible focus and touch improvement, and frontend coverage from PR #70. Authenticated fixture journeys ran in Chromium. Full multi-browser, viewport, keyboard and screen-reader acceptance remains queued. |
| M-035 through M-043 | REVIEW_REQUIRED | Ticket extraction is manual by default. Explicit Anthropic and Bedrock adapters retain mock coverage. WebP requires a matching RIFF container. Chromium verifies autofill with manual submission. Hebrew PaddleOCR and HeOCR field-level evaluation and OCR fixture disposition remain open. |
| M-044 through M-051 | REVIEW_REQUIRED | Explicit assistant provider configuration, whole-turn deadline, output cap, and deterministic tool tests. Live model behavior, shared per-user budgets and fuller conversation security acceptance remain open. |
| M-052 through M-059 | BLOCKED_DATA | Published layer metadata checked. Collection reliability, source rights, event publication history and point-in-time enrichment need further evidence. [Layer metadata](../audits/local-data-audit-2026-12-02.md#municipal-layer-metadata-refresh-december-4-2026) |
| M-060 through M-070 | REVIEW_REQUIRED | Forecast timing corrections and offline tests live on a separate research branch. Existing benchmark reports are historical. Production forecast serving requires explicit approval and adequate real observation history. |
| M-071 through M-073 | REVIEW_REQUIRED | The real YOLO check passed in CI. Production camera scope stays vehicle-counting only. Continuous occupancy reconciliation and privacy acceptance remain open. |
| M-074 through M-079 | REVIEW_REQUIRED | JWT signing and startup share a 32-byte production minimum, and known internal-key placeholders are rejected. Roles still resolve from the database. Existing auth, ownership and isolation regressions ran in CI. A complete endpoint authorization matrix, Python dependency audit, retention review and independent application security review remain open. |
| M-080 through M-089 | IMPLEMENTED_PENDING_INTEGRATION | Existing route policy, query batching and deployment gates are in place. Incremental forecast rebuilds on real data, load measurements, multi-instance limits, backup restores and infrastructure acceptance remain open. AWS Price List access returned an expired-session error, so the architecture options list cost inputs rather than verified totals. [Deployment options](../deployment.md#cloud-options-for-owner-review) |
| M-090 through M-100 | REVIEW_REQUIRED | Offline checks, baseline CI, selected real dependencies and Chromium fixtures provide regression evidence. Integrated local and live provider journeys are outstanding. No product acceptance score is assigned without those results. |

Booking requests reserve and charge only upon host approval. A driver may
cancel pending or confirmed bookings. Host decline and expiry release a pending
request without a charge. Instant cancellation marks the mock payment refunded.
In-use and completed rows remain replayable through their original operation.
This checkpoint adds no transition into those states. A protected internal sweep
can expire pending requests whose start time has arrived. Scheduling the sweep is
an environment decision. The approval path enforces the same deadline. The frontend
preserves the quote and operation key in the current tab through refresh and can
explicitly retry an uncertain request after quote expiry.

An exact tariff needs a verified operator identity, authoritative source URL,
effective date range and supported billing rule. The calculator supports a flat
hourly price, a verified maximum per entry, and a verified maximum per elapsed
24-hour period. Other operator rules remain unavailable until supported and
verified. The budget admits exact totals only. Unknown-price alternatives stay
outside the budget results.

## Verification queue for a disposable local stack

Associate all results with `git rev-parse HEAD` on PR #72. Use a new Compose
project and new database names. The pytest fixtures recreate tables, so
`TEST_DATABASE_URL` must point at a disposable test database. The acceptance
database used by the running services must be separate.

| Step | Command or dependency | Acceptance evidence |
| --- | --- | --- |
| Database and migration | `docker compose -p just4park-acceptance up -d postgres`. Run `alembic upgrade head && alembic check` with `DATABASE_URL` pointing to the new project on port 5433. | PostgreSQL healthy with vector and btree_gist. Migration head `f3a9b7c1d5e2` and no pending schema operations. |
| Backend suite | Create a separate database with `docker compose -p just4park-acceptance exec -T postgres createdb -U postgres just4park_test`. Run `TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5433/just4park_test pytest -q -rs --ignore=tests/ai_service/test_golden_live.py -k 'not live_bedrock'`. | No failing tests or unexpected skips. Retain pytest JUnit results. |
| Booking and personalization | Run `pytest -q tests/marketplace_service tests/user_service` against that disposable test database. | One reservation and payment per operation, expired requests stay terminal, no protected interval is lost, and accounts remain isolated. |
| Service readiness | Start the Compose service stack with separate acceptance data. Check each service's `/health` endpoint after migrations. Leave paid providers disabled. | Healthy application and database checks. Settings match the intended local environment and opt-ins. |
| Fixture browser acceptance | `cd frontend && npx playwright test --project=chromium e2e/offline-journeys.spec.ts e2e/navigation.spec.ts e2e/smoke.spec.ts e2e/search-form.spec.ts`. | The API fixtures and Chromium exercise app rendering, strict budgets, GPS, map selection, mock confirmation, retry, cancellation, assistant failure and logout. |
| Real service journeys | Point the dev proxy to the disposable services. Enable request booking only in that stack. Run `E2E_REAL_BACKEND=1 npx playwright test --project=chromium e2e/journeys.spec.ts`. | PostgreSQL-backed search, quote, confirm, cancel, host approval, account switching and manual appeals flow. |
| Appeals and OCR | Run `pytest -q tests/appeals_service -k 'not live_bedrock'`. Run the real browser autofill test with installed Chromium. Use synthetic or anonymized documents for local OCR evaluation. | Private encrypted uploads, validated file type, owner-only access, manual field correction, and no browser submission. Record field error rates before choosing an OCR engine. |
| Provider failure and capacity | Use fake routing, AI and OCR providers in an isolated multi-instance stack. Exercise 10, 50, 100, 250 and 500 users only after agreeing a load environment. | Bounded calls and retries, shared admission limits proven, no fabricated route or price, and captured latency, errors, CPU and memory. |
| Restore and data collection | Restore an encrypted backup into an isolated database and compare counts, constraints and selected read flows. Run authorized GIS collection and record timestamp freshness, cadence and gaps. | Review measured recovery time and data-loss window. Establish forecast readiness with at least 28 quality-controlled real days plus independent validation. |

## Verification summary

- Local Chromium passed 27 checks, including 12 authenticated journeys with
  intercepted API responses. The API fixture suite also runs in the integration
  workflow. Authenticated real-backend browser journeys are still queued.
- Frontend lint, 189 Vitest tests across 32 files, TypeScript and the production
  build passed with the new dependency pins.
- The npm production audit returned zero advisories. The full dependency tree
  still reported seven moderate and two low findings. An audit is evidence for
  the known advisories returned by the registry on this date.
- The separate forecast research branch passed 204 local forecast tests and
  exact-head CI on `98053b44cac361f5e6140f4d3ee22c5041fe5236`.
  [Research CI](https://github.com/Alon-ds/just4park/actions/runs/47346034228)
- Setup must use a production JWT signing key of at least 32 bytes. Replacing
  an existing key invalidates tokens signed by the previous key. Confirm
  configuration and rollout before staging.
- The new booking enum value is additive. A rollback to an application version
  that does not recognize expired rows requires compatibility testing. Keep
  backups and restore verification in an isolated database before release.

## Owner decisions

- Independent review of PR #72 and disposition of superseded open PRs.
- Rental eligibility policy and commercial GIS and tariff source rights.
- OCR fixture disposition and the scope of local OCR and paid provider validation.
- Request-booking, historical forecasting, assistant and extraction activation by environment.
- Protected merge requirements, cloud cost budget and staging authorization.
