# Appeals regression and independent review results

Updated: 2026-12-09. Verification used a disposable PostgreSQL instance created for this sprint. No existing application database or historical runtime was modified.

## Sprint 01 execution evidence

- `TEST_DATABASE_URL=... JUST4PARK_ALLOW_DESTRUCTIVE_TESTS=appeals_sprint01_app_test .venv/bin/pytest -q tests/appeals_service` — **98 passed, 3 skipped**. Skips are live Bedrock tests requiring AWS credentials and local ticket fixtures.
- `npm test` from `frontend/` — **34 files passed, 265 tests passed**.
- `npx tsc -b --pretty false` — passed.
- `npm run build` — passed; Vite produced the production bundle.
- `npm run lint` — passed.
- `.venv/bin/ruff check services/appeals_service tests/appeals_service` — passed.
- `.venv/bin/ruff format --check services/appeals_service tests/appeals_service` — 19 files already formatted.
- `.venv/bin/mypy services/appeals_service` — no issues in 12 source files.
- Fresh isolated `alembic upgrade head` — passed through `b7c9d1e4f602`; `alembic current` confirmed that head. `appeals.violation_date`, `appeal_documents.ciphertext`, and `appeal_drafts.approved_at` were nullable; `fields` and `answers` were not nullable.
- An initial test DB run failed because vector extension was missing; after creating it in the isolated DB, it exposed missing `btree_gist`; adding that extension in the isolated DB allowed the suite to run. No privileges were broadened on the limited API test role.
- The local frontend typecheck initially failed on unrelated dirty Search/Marketplace files (`AvailabilityEvidence.observed_at`). Owner commit `f071c1f` incorporated type declarations; the final typecheck/build passed.
- `git diff --check` — Appeals changes passed. It reports pre-existing trailing whitespace in the unrelated `docs/audits/prediction-v3-checkpoint-02-2026-12-08.md` change.

## Static results

- Alembic source graph: one head, `b7c9d1e4f602`.
- Appeal service has existing tests for API lifecycle, extraction validation, draft/deadline behavior, upload deduplication, cross-user access, and submission idempotency.
- Offline Bedrock diagnostic tests cover missing credentials, generic failure, empty response and success only.
- Frontend journey test includes extraction-disabled upload guard; no Appeals browser suite was run.
- Historical test outcomes remain distinguished from the actual Sprint 01 runs above.

## Regression candidates to implement next

1. Leading-zero extraction response persists unchanged through manual confirmation and draft package.
2. Parseable but invalid Bedrock output shape fails closed without coercing list/dict/object values to user-visible strings.
3. Expired credential error triggers fresh boto3 client and one successful retry; retry failures remain actionable.
4. Draft approval invalidates on every material source change, including answers, extraction rerun, and confirmed fields.
5. Deadline remains unavailable when service/receipt date, notice type, or source verification is absent.
6. Upload content parser rejects corrupt or pathological files in a bounded isolated path.

## Final gate

Do not claim production readiness. Isolated Appeals and frontend unit/build evidence is now available. Playwright, live AWS, existing development database upgrade/downgrade, and active-root service HTTP verification remain unverified.
