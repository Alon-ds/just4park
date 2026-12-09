# Appeals Sprint 05B execution record

Date: 2026-12-09 (Asia/Jerusalem)  
Checkout: `devloper`, HEAD `13c493b38a07a61bfde311d6e189904418cb69b2`  
Runtime: Compose project `just4park`; Appeals and frontend image revision labels remain `ed403fe-dirty`.

## Completed and verified

- Added a separate disabled-by-default draft provider setting. Draft creation remains deterministic unless an authenticated user explicitly requests `provider=bedrock` and operators separately enable both the provider and feature flag. Provider errors fall back to a deterministic draft. Draft provenance is stored without a confidence score.
- Added `appeal_drafts.generation_metadata` in migration `b8c1d2e3f405`. The Alembic graph is linear and has one head.
- Improved the Hebrew request text to avoid the unconditional cancellation assertion, identity placeholders and empty section 4. Inspector-conduct content stays conditional; evidence numbering follows the sections actually present.
- Added the Hebrew location-inference note and clarified the user-facing actions for steps 2 and 3.
- Kept all legal registry records `pending_legal_review`; no legal source became active.
- Discovered the official Tel Aviv cancellation journey read-only. The official listing links to `https://parking.tel-aviv.gov.il/ParkingReports?reportType=cancel`; it redirects to the identification step. The screen exposes five steps. Step 1 requires an identity type and number plus a delivery channel and phone/email; a CAPTCHA field is present. No data was entered, no CAPTCHA or OTP was attempted, and no request was submitted.

## Verification

- Appeals backend suite on isolated tmpfs PostgreSQL: **170 passed, 3 skipped**.
- Appeals frontend component tests: **10 passed**.
- Appeals Playwright grep across Chromium and mobile Safari: **10 passed, 2 skipped**. The end-to-end API behavior is mocked; no authenticated live user data was used.
- Focused city-normalization/drafting tests: **21 passed**; database guard tests: **20 passed**.
- ESLint, TypeScript production build, Ruff, mypy (6 files), and `git diff --check`: passed.
- Protected backup rehearsal at current source label `13c493b-dirty`: restored the protected 2026-12-09 14:52 dump to tmpfs, then guarded `alembic upgrade head` reached `b8c1d2e3f405`. Repeating `upgrade head` succeeded. At head the restored data still had 3 appeals, 3 appeal documents and 8,463 occupancy snapshots; 3 appeals remained joined to their documents. The new evidence and archive tables were empty. Required new indexes, `uq_snapshot_cycle_lot`, and `generation_metadata` were present. Downgrade to `b7c9d1e4f602` and re-upgrade preserved the same historical appeal, document and occupancy counts. This was an isolated rehearsal only.
- Active DB remains at `b7c9d1e4f602`; current read-only counts are 3 appeals, 3 appeal documents and 9,215 occupancy snapshots. No active migration was applied.

## Runtime observation

- `http://127.0.0.1:5199/` and Appeals `/health` return HTTP 200. Opening `/appeals` without an authenticated browser session redirects to `/login`; no user login was attempted.
- The frontend container has a bind mount from the current checkout, while the Appeals backend is the old `ed403fe-dirty` image and has no source bind mount. The current source API and runtime are therefore not synchronized.
- The active runtime was not restarted or recreated. The new schema field is unavailable until the approved migration and runtime cutover.

## Not ready for GREEN

- **AI drafting:** default-off and no paid/live invocation occurred. The current model path is not production-ready: it does not yet implement the requested structured fact/source identifiers, validate every generated claim against approved facts and legal sources, or provide the requested missing-information/conflict/warning schema. Keep the flag off pending that work and a separately authorized mocked-provider validation.
- **Identity extraction:** applicant name and Israeli identity number were not added to extraction. Existing manual form input remains; no identity was inferred or extracted.
- **Municipal automation:** the current customer flow still exposes the existing downloadable autofill package and Python setup instructions. The secure owner-bound short-lived local browser session and one-click UI were not implemented. Do not use this feature with real data until that local automation exists and is tested. Current official-form mapping stops before OTP-protected fields; confirmation page, attachment limits and post-auth selectors are unknown.
- **Live acceptance:** local login, authenticated existing appeal, real Bedrock inference, municipal real-data fill and submission were not attempted. Municipal submission remains manual and user-controlled.
- **Cutover:** active migration and container replacement remain unperformed. Do not run cutover until the owner approves them and confirms the current runtime config/secrets remain valid.

## Credential hygiene follow-up

A temporary test-environment file containing randomly generated PostgreSQL credentials was accidentally included in commit `13c493b`, which is also the observed `origin/devloper` head. Those credentials were valid only for the isolated tmpfs test container. That container and the credential file have since been removed, so the values are no longer usable. The local deletion is staged in the shared checkout. No production credential or Bedrock secret was involved. Do not rewrite or force-push branch history under the current instructions; remove the file with a normal approved follow-up and assess remote history cleanup under owner control.

## Owner actions before broader acceptance

1. Review/approve the proposed active migration and runtime cutover separately.
2. Keep AI drafting disabled until structured output and grounding validation are complete; separately authorize any first paid inference.
3. Provide an approved authenticated municipal test process and explicit authorization before real personal data is sent to the Tel Aviv portal. Do not bypass CAPTCHA/OTP.
4. Decide how to handle the already-shared commit containing expired test-only credentials; no branch history rewrite was attempted.

Status: **PARTIALLY VERIFIED**. Source, API suite and isolated migration rehearsal passed; live runtime integration, safe local browser automation and legal review remain open.
