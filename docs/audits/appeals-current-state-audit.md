# Appeals system current-state audit

Date: 2026-12-08  
Baseline: `devloper` at `5e075db2806df2defbee067211ac68be2a6e50e6`  
Working tree: pre-existing changes are present in Search/Marketplace files; preserved untouched.

## Scope and evidence

Read the root `AGENTS.md` and `CLAUDE.md`, current Appeals routes/services/models/schemas, migration history, Compose configuration, existing Appeals tests, and local runtime inventory. No production systems were accessed, no service was restarted, no database was modified, and no paid AI inference was called. GitHub PR/issue evidence and AWS account/model availability were not obtained in this execution.

## Summary

Appeals is an integrated FastAPI service on port 8005 with React UI at `/appeals`, Vite proxying `/api/appeals` to 8005, encrypted ticket uploads, extraction adapter, user-confirmed fields, deterministic draft generation, approval hashing, local browser autofill, and a user-reported submission flow. The service tests cover upload, ownership, deduplication, draft lifecycle, deadlines, and user-controlled submission.

The system is not production-ready as a legal procedure engine. Its active deadline calculation is a hard-coded 90 days from violation date, while the user-facing rules describe the corpus as sample guidance and say to verify current law. Legal procedure, notice type, receipt date, and legal effective dates are not modeled separately. Unverified rules must remain disabled pending authoritative review.

## Confirmed findings

1. `services/appeals_service/services/rules.py` calculates deadline as `violation_date + 90 days`; `payment_deadline` is separately extracted and is not used for appeal deadline (covered by `test_payment_deadline_not_used_as_appeal_deadline`). This is an unverified procedural rule and a release blocker for legal deadline claims.
2. `services/appeals_service/services/extraction.py` keeps ticket numbers as strings and preserves leading zeroes. The UI strips non-digits before sending; schema requires 5–15 digits. Existing tests do not directly cover an extraction response containing a leading-zero ticket number.
3. The Bedrock adapter builds a client once, retries once after a narrow set of expired-token error codes, and parses returned text as JSON. It catches malformed JSON as an empty mapping. There is no explicit adapter-level retry/backoff for throttling/timeouts and no structural schema validation before normalization.
4. `get_extractor()` caches the provider globally for the process. Provider selection is configuration-time behavior; changing environment configuration requires process restart.
5. Ticket file validation checks size, declared MIME, and magic bytes; WebP container size/marker is checked. Content is Fernet encrypted in the database, purged after 90 days, and production startup requires a key.
6. Ownership is checked before record-level API actions. Database constraints prevent duplicate active ticket identity per user and draft version collisions. Submission recording is idempotent by key and requires a user-provided confirmation reference; the application does not submit the municipal form.
7. Current Alembic source has one head, `b7c9d1e4f602`; Appeals table migration is `d4e5f6a7b8c9`. This is static graph evidence, not a live database migration-state check.
8. The local machine has active processes on Vite 5199, host Python 8001–8005, and Docker-published 18101–18106 plus 5433. The 181xx containers identify as historical `j4p-canonical-*`; the 5433 Compose project labels point to `/Users/alon/Desktop/just4park-canonical-5199`. Per repository policy, those historical runtime targets were not called or changed. Therefore current active Appeals behavior/source SHA is unverified.
9. `docker compose ps` from the active root showed only `just4park-postgres-1` (healthy, container port 5432, not published by this project invocation). No active-root Appeals container was shown.
10. `devloper` is at `5e075db...`, ahead of `origin/devloper` by one commit; `git ls-remote` confirms origin devloper at the same SHA. Local branch `main1` exists but branch-name policy identifies `main-1` as the release branch; remote `main-1` currently points to `6bfd9c1...`. The local/remote baseline comparison needs owner policy reconciliation before promotion.

## Explicitly unverified

- PRs #79, #96, #101, #102, #103, #105, #109, #112 and issue #59: not inspected through GitHub API/UI.
- Bedrock model ID `us.anthropic.claude-sonnet-5-5`: no AWS metadata or official documentation verification performed; no credentials or paid request attempted.
- Live database schema, Alembic version, records, restart persistence, and test DB isolation.
- Current legal procedure and 2026 traffic-law changes.
- Full browser E2E, Playwright municipal form compatibility, and production security posture.

## Decision

REQUEST_CHANGES for release readiness. The work package audit is partial; production release is not approved. The highest priority is authoritative legal review of deadlines/procedure, source-matching local runtime validation under the current workspace policy, and independent read-only AWS/GitHub verification.
