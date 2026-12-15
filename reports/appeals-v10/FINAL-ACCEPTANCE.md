# Appeals V10.0 — engineering acceptance (12 December 2026)

## Decision

**AMBER for local deterministic workflow; RED for live AI and production readiness.** Legal Agent V1.0 RC1 is integrated in source and a safe image is prepared, but the authorized live Sonnet evaluation failed on the first request. No AI-generated appeal or revision was accepted. The active Appeals container was deliberately not replaced because the specified evaluation gate did not pass. No live model capability or unapproved legal source was activated.

## V10.1 runtime debugging

CloudTrail request `e4a4fd9e-1902-4789-8837-e797774189c7` at `2026-12-12T00:26:38Z` is the corrected Appeals evaluation request: model `us.anthropic.claude-sonnet-5`, macOS/Boto3 caller, no AWS error, and usage `5292` input / `2500` output tokens. The application had already reserved the second ledger entry, but its historical logs only retained the sanitized `provider_failure`; they did not preserve the original exception. Because CloudTrail proves the response completed, a botocore read timeout is ruled out for this request. The confirmed failure boundary is response processing after Converse (structured tool extraction, Pydantic/grounding validation, or reconciliation); the exact sub-stage cannot be recovered retroactively without the new diagnostics.

The runtime now emits sanitized stage records for token counting, reservation, Converse response (request ID, latency and usage), parsing, validation, reconciliation and exception type. It never logs prompts, narratives, credentials or personal data. Sonnet 5.5 and Haiku 5.5 events were traced to a Linux EC2 caller using `langchain-aws`, separate from the local Appeals macOS caller, and were not attributed to Appeals.

The final authorized attempt confirmed the previously unproven cause: `botocore.exceptions.ReadTimeoutError` at the `invoke` stage after 36,060 ms. No model output was received and no usage was reconciled by the application. The coherent timeout fix is now 120 seconds for the SDK read timeout and 150 seconds for the application operation. The third reservation remains preserved; no retry is permitted.

The evaluation configuration now allows three cumulative requests and 6,000 output tokens, with the existing 20,000 input limit and USD 5 ceiling. The service logs `stopReason`, response block types, tool names, request ID, usage, latency and processing stage. `max_tokens` is rejected as `truncated_structured_output` only after verified usage reconciliation; malformed tool output and malformed structured output remain fail-closed. The final attempt timed out before a response, so no Hebrew appeal was generated and no website AI screenshot can be supplied.

## Integration

- Runtime prompt: `services/appeals_service/legal_agent/runtime/legal-drafting-v1.0.md`; version `israeli-parking-legal-agent-v1.0-rc1`. The V0.1 runtime prompt is retained.
- The existing structured input supplies confirmed ticket facts, classification, user narrative, selected grounds, relevant answers, evidence descriptions and approved legal records. Source applicability uses the offense date when present. It does not assert a filing route: `procedure_status` is `unverified`.
- The source research package remains frozen. Its 22 source records are inactive; 42 argument entries are issue-spotting material only. None is available to the model as approved authority. No offense-code mappings were added.
- `jsonschema` Draft 2020-12 validation of the V10 release schema and its positive/negative examples now runs in tests, alongside the existing Pydantic output and grounded-claim validator. The JSON Schema validator is a development dependency. Application output validation remains Pydantic plus claim checks.
- Confirmed facts, classification and privacy boundaries are covered by existing tests. This does not constitute legal entailment proof.

## Controlled Sonnet evaluation

- AWS `GetInferenceProfile` confirmed `us.anthropic.claude-sonnet-5` is ACTIVE, routing in US East/West. Published US Geo standard rates used by the guard: $2.20 input and $11 output per million tokens.
- Synthetic parking appeal only; temporary guarded PostgreSQL database and fake document extraction. No RDS mutation or real document used.
- The prepared V9 evaluation limits were applied in the isolated test process: 2 requests, $5 reserved ceiling, 20,000 input and 2,500 output tokens, durable SQLite ledger outside Git. Live extraction was disabled.
- First attempt: 5,821 input tokens reserved (includes guard margin), 2,500 maximum output tokens, **$0.040307 reserved**. The actual model invocation was rejected with `ValidationException`: `temperature is deprecated for this model` (CloudTrail event `ec1393ff-5fdd-477c-89d0-5d201526ccff`, 11 Dec 2026 23:54:39 UTC). No output or usage tokens were returned. Actual bill is unverified; do not treat the reservation as a charge.
- The API returned a deterministic fallback with accurate provider metadata. It did not mislabel fallback text as AI. This is a critical validation failure, so the revision request was not made and no paid retry occurred. Ledger after the corrected attempt: 2 reserved requests, 0 reconciled, no remaining request allowance. The ledger was not reset.
- The incompatible `temperature` parameter has been removed from Converse configuration, and mock regressions assert both its absence and explicit disabled Thinking in Converse/Mantle. The corrected attempt consumed the final authorized request slot but still failed before usage reconciliation with a provider failure; no retry was made.
- No actual Sonnet Hebrew appeal, revision, usage or latency assessment exists for V10. The model output could not be validated or persisted; a revision was not permitted. No AI screenshot can truthfully be provided. Two requests could not establish corpus quality even if both had succeeded.

## Tests

- Guarded isolated Appeals suite before final parameter fix: **234 passed, 2 skipped**; temporary database removed.
- V10 JSON Schema and Pydantic contract check: **passed**.
- Drafting/Bridge focused suite: **62 passed, 1 opt-in paid test skipped**.
- Frontend unit tests: **23 passed**. ESLint, TypeScript and Vite production build passed.
- Playwright with mocked APIs: initial **9 passed, 1 mobile Safari timeout**; the timed-out test passed on isolated rerun with 60-second limit (33.6 seconds). Browser screenshots below show mocked data, not live AI.
- Ruff and mypy focused checks passed. `git diff --check` passed. A separate mypy invocation reported pre-existing errors in `scripts/database_target_guard.py` when its scope was expanded; those files were not edited for V10.

## Four-step workflow and municipal boundary

1. Ticket upload/manual correction/confirmation and failure handling are exercised by API and mocked browser tests. Live extraction remains disabled.
2. Circumstances, ground suggestions, answers, stale-draft invalidation and privacy checks are covered by tests. The source package is not an approved law corpus.
3. Draft persistence, editing, approval invalidation and provider provenance are covered by backend tests. Real Sonnet drafting failed at request validation; no live draft acceptance.
4. Approved-hash/consent and Local Bridge behavior are covered by mocked tests. The active Bridge remains disabled for live transfer. The official parking route is `https://parking.tel-aviv.gov.il/ParkingReports?reportType=cancel`; post-authentication selectors and owner-controlled submission remain external gates. HTTP 202 is not proof of successful form filling.

Mocked screenshots: [ticket](screenshots/01-ticket-1440.png), [circumstances](screenshots/02-circumstances-1280.png), [draft](screenshots/03-draft-1280.png), [submission](screenshots/05-submission-1440.png).

## Runtime, rollback and remaining gates

- Before cutover, active Appeals image was `sha256:715b971aa0c358decb0383e82d3542fca4f640fd543d10d10ca8030c5885aad2`, with healthy `/health` and database status `up`.
- Effective active configuration has extraction disabled, deterministic drafting, AI drafting false, max requests 0, max cost 0, persistent `appeals_budget` volume. The V9 evaluation overlay is not in the active Compose configuration.
- Prepared V10 safe image: `sha256:eb465e5b0e17d7386e2aa389d3375b6a78cb481fc49542d32b1148f9a5de9b7b`. Its isolated process loaded `israeli-parking-legal-agent-v1.0-rc1`; the rejected `temperature` argument is absent. It is **prepared only**. No active container replacement occurred. Rollback therefore requires no runtime action; retain the existing image and volume. If later activated, reapply the safe Compose overlay and replace Appeals only, then verify health and record count.
- Remaining gates: a new explicitly scoped paid evaluation after the request fix; successful grounded draft and revision; owner-authenticated municipal selector verification; qualified legal review of any sources; separate production authorization. Do not enable paid AI or municipal transfer on the current active runtime.

## Scoped staging proposal

For the remaining working-tree changes, stage only `drafting.py`, `tests/appeals_service/test_drafting.py`, this report and its four synthetic screenshots. The runtime prompt, opt-in paid test, `pyproject.toml` and `uv.lock` are already tracked in the shared checkout after concurrent commits during this task; review that history before any release action. Exclude concurrent Prediction/Search/Marketplace changes and frozen Agent 1 research files. This agent performed no commit, push, merge or deployment.

## Team lead summary (עברית)

הסוכן המשפטי V1.0 שולב בקוד עם בקרת מקורות ותקציב. שתי בקשות Sonnet הוקצו במסגרת המכסה: הראשונה נדחתה בגלל `temperature`, והשנייה לאחר התיקון הסתיימה ב־`provider_failure` בלי פלט או usage מאומת. לכן לא בוצע revision. המערכת המקומית הפעילה נשארה במצב בטוח עם ניסוח דטרמיניסטי, וחילוץ וניסוח AI כבויים. נדרשת הערכת AI חדשה ומוגדרת מראש לפני הפעלה, וכן אישור משפטי למקורות ואימות ידני של טופס העירייה.
