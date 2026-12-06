# Appeals Automation and Cloud Readiness

Audit date: 2026-12-06. This is a living implementation backlog. `VERIFIED` means the
repository behavior or evidence was inspected; it does not imply production readiness.

## Current state

### Architecture

```mermaid
flowchart LR
  UI[React AppealsPage] -->|authenticated API| API[FastAPI appeals service]
  API --> DB[(PostgreSQL: Appeal, AppealDocument, AppealDraft)]
  API --> ENC[Local encrypted document bytes]
  API --> EX[Claude vision provider]
  API --> BR[Bedrock vision provider]
  API --> RULES[Local procedure and ground registry]
  API --> DEMO[Synthetic demo form]
  UI -->|download package| LOCAL[User-owned visible Chromium]
  LOCAL -->|manual navigation and fill only| AUTH[Tel Aviv public entry page]
  USER[User] -->|reviews and submits manually| AUTH
  USER -->|reports visible confirmation| API
```

The existing workflow is an authenticated upload, server-side extraction, field review,
question/evidence collection, draft generation/editing/approval, and local browser autofill.
The server encrypts the uploaded file and expires it after 90 days. Ownership is checked for
appeal and document operations. Drafts are versioned and hash-bound approvals are invalidated
when relevant content changes. A local visible browser fills uniquely labelled empty fields and
never ticks declarations or submits. Final status is `submitted_by_user`, recorded only after a
user supplies a confirmation reference. The demo form and browser script are not a cloud worker.

The branch adds a fail-closed municipality gate: the real Tel Aviv profile remains unverified and
unauthorized; `MUNICIPALITY_AUTOMATION_ENABLED` and `FINAL_SUBMISSION_ENABLED` default to false;
production startup rejects either enabled flag; API and local package checks require both the flag
and a verified, explicitly authorized mapping. The demo path remains available. This gate does not
establish municipal authorization or make the live integration operational.

### Existing capabilities and gaps

| Area | Existing implementation | Main gap / limit |
| --- | --- | --- |
| Upload and document lifecycle | MIME allowlist, magic prefix, 10 MiB cap, SHA-256, Fernet ciphertext, 90-day purge | No provider abstraction, malware quarantine, PDF safety pipeline, or S3 integration |
| Extraction | Claude Sonnet and Bedrock vision providers, structured field cleanup and validation, retries | No PaddleOCR/HeOCR reconciliation, measured-vs-model confidence distinction, preprocessing/evaluation corpus, or category model |
| User review | Editable extracted fields, confidence/uncertainty and source, answers/evidence, editable draft | No detailed provenance, procedure-source registry metadata, dynamic missing-fact interview, or factual-grounding evaluator |
| Draft and approvals | Versioned drafts, citations, text hash, draft approval, manual final confirmation | No durable general audit/status event history; no explicit legal-review release gate |
| Browser | Standalone local Playwright script, visible Chromium, label matching, origin check, mock page | No Playwright service/worker, same-session takeover, attachment upload/receipt checks, persistent state machine, browser isolation or cloud resume |
| Municipal adapters | One unverified Tel Aviv landing-page profile; synthetic demo form | No verified field mapping, procedure-specific routing, registry/version compatibility, authorization evidence or production gate |
| Frontend | Appeals upload/review/draft/autofill/manual submission flow | No browser-session/takeover/status UI, no attachment receipt or automation failure recovery |
| Cloud/deployment | Existing Compose and EC2/systemd deployment material; Bedrock option | No S3/SQS/browser-worker implementation, no isolation/cost benchmark, and no validated staging plan |
| Security/operations | Authentication, ownership checks, encrypted local document bytes, safe manual submit boundary | Threat model, retention controls, provider retention review, redacted tracing, metrics and operational runbooks remain incomplete |

### Baseline and repository notes

- Original checkout: branch `main`, HEAD `42f79918`; it tracks `origin/main` but was 1 commit ahead
  and 67 behind after fetching. Its ahead commit contains unrelated snapshots, including local
  OCR images. It also has a modified nested worktree entry. Neither was changed.
- Current upstream snapshot: `origin/main` at `7f6cb5b5` (PR #64 merge). A separate worktree and
  branch `codex/appeals-cloud-readiness` were created from this SHA for isolated work.
- Open PRs and latest CI were queried with `gh`: on `7f6cb5b5`, CI run `47529752986` failed in
  backend tests (582 passed, 10 skipped, 1 failed); Ruff, mypy and frontend lint/tests/build
  passed. The failure is `tests/public_lots_service/test_pricing.py::test_price_quote_uses_server_side_gis_tariff`
  (`total_agorot` was 0, expected 3750). This is outside appeals but blocks the repo-wide baseline.
  Run `47524177595` succeeded on the earlier `05b1aa90` SHA. CI is commit-specific.
- Root cause: `/v1/pricing/quote` treated any numeric `tariff_day` as a verified hourly rate,
  despite missing billing-unit and interval evidence. The branch now returns an unavailable quote
  with `total_agorot=null` for raw GIS values and updates the frontend/API contract accordingly.
  This is conservative and matches the existing `/v1/lots/{id}/price` behavior; no exact price is
  claimed without verified billing semantics. Six database-independent pricing tests, including
  a direct route test, pass; SearchPage tests (19) and the frontend production build pass. CI and
  the database-backed API regression remain pending.
- Local toolchain initially had Python 3.15, no global pytest/mypy; project targets Python 3.12.
  The existing checkout has a Python 3.13.18 `.venv` with pytest, Ruff 0.8.6 and mypy 1.13.0.
- Baseline `.venv/bin/pytest -q` was started in the original checkout but generated sustained
  database-related errors and was interrupted; no complete local test count is claimed. Re-run
  against a disposable Postgres configured through `TEST_DATABASE_URL`.
- Appeals API integration tests were attempted against a newly created disposable pgvector
  container on port 55436. Container initialization caused connection resets; after it became
  ready, Postgres logged a checkpoint taking several minutes and a single API test remained in
  database fixture setup for 57 seconds without executing. The test was interrupted before any
  test ran. Database-backed test evidence remains blocked by local container I/O performance.
- Focused extraction unit tests passed after the provenance changes: 24 passed, 2 skipped.
- Fail-closed authorization checks passed with production-setting and browser-package tests; the
  selected database-independent appeals/security run passed 47 tests with 3 skipped.
- Frontend lint passed; full Vitest passed (18 files, 97 tests), focused AppealsPage tests passed
  (5 tests) after the final label change, and Vite production build passed.
- `ruff check .` and `ruff format --check services tests alembic scripts lambda` passed after
  formatting the changed Python files. A repository scan for Hebrew code points returned no
  matches in source/config/docs; localized UI/test fixture strings use Unicode escapes.
- Local `mypy services tests` did not complete within 13 minutes under Python 3.13 and was
  interrupted. It reported errors in existing production-guard, Lambda test and RAG test code.
  Upstream CI's mypy job passed on the base SHA; changed-file mypy verification is still needed.
- Docker is installed (`29.9.3`); no container-dependent tests have been run yet.
- No live municipal page, production AWS account, resources, authorization letter, or staging
  environment has been verified. No external service was submitted to or modified.

## Implementation backlog

Statuses: `NOT_STARTED`, `IN_PROGRESS`, `IMPLEMENTED`, `TESTED`, `VERIFIED`, `BLOCKED`,
`NOT_APPLICABLE`. Priority: P0 safety/security gate, P1 core local workflow, P2 cloud/scale,
P3 release operations. Dependencies reference task IDs.

| ID | Task | Depends on | Priority | Status | Evidence / next action |
| --- | --- | --- | --- | --- | --- |
| 001 | Inspect Git, remote, commits, PRs and CI | — | P0 | VERIFIED | See repository notes; reconcile local checkout before integration. |
| 002 | Map services, frontend, models, migrations and deployment | 001 | P1 | VERIFIED | See architecture and repo tree; add service-level ownership map if needed. |
| 003 | Audit appeals, OCR/AI providers, documents and tables | 002 | P1 | VERIFIED | Existing service/model details summarized above; inspect provider runtime next. |
| 004 | Audit appeals frontend upload/review/submission | 002 | P1 | VERIFIED | `frontend/src/pages/AppealsPage.tsx`; run component tests. |
| 005 | Run baseline tests, lint, type checks and builds | 001 | P0 | IN_PROGRESS | CI: Ruff/type/frontend pass, backend 582 passed/10 skipped/1 pricing failure. Local run: 197 passed/8 skipped/183 DB setup errors before interruption. Appeals DB tests blocked by slow container I/O; frontend/Ruff passed; local mypy incomplete. |
| 006 | Publish gap analysis and dependency-aware plan | 001-005 | P1 | IMPLEMENTED | This document; revise with baseline results. |
| 007 | Validate PaddleOCR Hebrew integration | 003 | P2 | NOT_STARTED | No integration found in inspected extraction service; verify dependencies and authorized fixtures. |
| 008 | Validate HeOCR integration | 003 | P2 | NOT_STARTED | No integration found in inspected extraction service. |
| 009 | Validate Claude Sonnet vision and structured output | 003, 005 | P1 | NOT_STARTED | Code path exists; run provider-independent contract tests, live only with credentials/consent. |
| 010 | Define a common extraction-provider contract | 009 | P1 | NOT_STARTED | Existing `Extractor` protocol is a starting point; define provenance/capability contract. |
| 011 | Add image preprocessing and safe PDF support | 010 | P2 | NOT_STARTED | Preserve originals; define resource and page limits first. |
| 012 | Add field provenance and confidence semantics | 010 | P0 | TESTED | API distinguishes model-reported, validation-adjusted, unavailable and user-confirmed confidence; verification status is separate. Focused extraction tests pass. |
| 013 | Reconcile OCR and AI outputs | 010-012 | P2 | NOT_STARTED | Define conflict rules and no-invention behavior. |
| 014 | User correction and uncertain-field approval | 012-013 | P1 | IMPLEMENTED | Current editable fields/source exist; test and improve provenance presentation. |
| 015 | Build authorized synthetic extraction evaluation set | 011-014 | P2 | NOT_STARTED | Synthetic data only; no real customer documents. |
| 016 | Audit AI appeal generation | 003, 006 | P1 | VERIFIED | Current drafting/rules path exists; perform structured prompt and grounding review. |
| 017 | Add structured fine-category classification | 016 | P1 | NOT_STARTED | Current route/rules do not cover all requested categories. |
| 018 | Build versioned authoritative procedure registry | 016-017 | P0 | NOT_STARTED | Require source URL, effective dates, jurisdiction and review status. |
| 019 | Add provenance-aware legal RAG | 018 | P1 | NOT_STARTED | Reuse current RAG components only after source/effective-date audit. |
| 020 | Discover evidence-supported appeal grounds | 019 | P1 | NOT_STARTED | Must distinguish evidence from user assertions. |
| 021 | Ask dynamic questions for missing facts/evidence | 017, 020 | P1 | NOT_STARTED | Manual review when procedure is uncertain. |
| 022 | Generate structured grounded drafts via provider abstraction | 019-021 | P1 | IMPLEMENTED | Current draft service exists; provider and grounding evaluation pending. |
| 023 | Check factual consistency and unsupported claims | 020-022 | P0 | NOT_STARTED | Block unsupported legal facts and user-event claims. |
| 024 | AI quality and refusal evaluation suite | 015, 023 | P2 | NOT_STARTED | Offline synthetic evaluation, no success claims without thresholds. |
| 025 | Audit PostgreSQL schemas and migrations | 002 | P1 | VERIFIED | Appeal, document and draft models plus migration exist; inspect migration runtime next. |
| 026 | Extend existing models without duplication | 025 | P1 | IN_PROGRESS | Existing entities cover core lifecycle; add only after state/audit design. |
| 027 | Define local/S3 storage provider interface | 025 | P1 | NOT_STARTED | Current encrypted bytes stored in DB; keep migrations backward-compatible. |
| 028 | Secure upload, content verification and metadata | 027 | P0 | IMPLEMENTED | MIME, magic prefix, size, hash and encryption exist; malware/quarantine gaps remain. |
| 029 | Verify ownership and document access controls | 028 | P0 | IMPLEMENTED | API tests cover cross-user read/delete denial; expand adversarial API cases. |
| 030 | Version drafts, approvals and status history | 026 | P0 | IN_PROGRESS | Draft versions/approval exist; append-only status and audit events missing. |
| 031 | Retention, deletion and cleanup | 028 | P0 | IN_PROGRESS | 90-day purge exists; deletion semantics and lifecycle verification remain. |
| 032 | Migration, rollback, backup and recovery checks | 025-031 | P1 | NOT_STARTED | Requires disposable Postgres and documented recovery fixture. |
| 033 | Inspect existing browser automation | 002 | P1 | VERIFIED | `scripts/appeal_autofill.py` is local standalone Playwright. |
| 034 | Add Playwright to service or worker | 033, 046 | P2 | NOT_STARTED | Do not move browser control server-side before isolation/takeover design. |
| 035 | Manage Chromium lifecycle | 034 | P2 | NOT_STARTED | Pin Playwright/browser pair and bound memory/time. |
| 036 | Support local headed browser | 033 | P1 | IMPLEMENTED | Existing script opens visible local Chromium. |
| 037 | Support Linux cloud browser | 034-035 | P2 | NOT_STARTED | Build non-root image and verify architecture. |
| 038 | Semantic discovery and deterministic mappings | 033, 055 | P1 | IN_PROGRESS | Current label matcher is generic; require reviewed unique mappings. |
| 039 | Add explicit form control handlers | 038 | P2 | NOT_STARTED | Never toggle consent, declarations or submit controls. |
| 040 | Support Hebrew and multiline form text | 038 | P1 | IMPLEMENTED | Existing Playwright fill and demo cover RTL text; expand edge cases. |
| 041 | Detect dynamic navigation/state | 038, 046 | P2 | NOT_STARTED | No live multi-step interaction has been verified. |
| 042 | Attach supporting files through verified upload controls | 041, 055 | P1 | NOT_STARTED | Separate local file selection from remote receipt evidence. |
| 043 | Validate each form step | 041-042 | P1 | NOT_STARTED | Unknown/multiple fields must stop for manual fallback. |
| 044 | Add bounded retries, timeouts and cancellation | 034-043 | P1 | NOT_STARTED | Never retry ambiguous final submission. |
| 045 | Enforce pre-submission human review boundary | 033 | P0 | IMPLEMENTED | Script never clicks submit; preserve as invariant. |
| 046 | Design BrowserSessionManager | 034 | P2 | NOT_STARTED | Durable lifecycle and isolation design precedes implementation. |
| 047 | Define browser-session ownership/lifecycle | 046 | P0 | NOT_STARTED | Authenticated owner, lease, expiry and cancellation required. |
| 048 | Detect human verification checkpoints | 046 | P1 | NOT_STARTED | Detect pause only; never solve/bypass verification. |
| 049 | Pause on human-required actions | 046-048 | P1 | NOT_STARTED | Persist state independently of queue messages. |
| 050 | Local visible human takeover | 046-049 | P2 | NOT_STARTED | Current flow is user-operated browser, not same-session worker takeover. |
| 051 | Authenticated cloud takeover provider | 046-049 | P2 | NOT_STARTED | Select provider after threat and cost review; no public VNC/debug ports. |
| 052 | Same-context secure pause and resume | 046-051 | P0 | NOT_STARTED | Resume only after expected state and owner are verified. |
| 053 | Expiry, heartbeat, worker lease and cancellation | 046-052 | P1 | NOT_STARTED | Persist job/session state; define crash semantics. |
| 054 | Concurrency, expiry, resume and crash tests | 046-053 | P1 | NOT_STARTED | Multi-user isolation is a release gate. |
| 055 | Define MunicipalityAdapter interface | 017, 018, 033 | P1 | NOT_STARTED | Keep demo independent; no unverified live adapter behavior. |
| 056 | Define adapter registry | 055 | P1 | NOT_STARTED | Match jurisdiction, category, procedure and mapping version. |
| 057 | Route fine and municipal procedures | 017, 055-056 | P1 | NOT_STARTED | Unknown categories go to manual review. |
| 058 | Tel Aviv parking adapter from authorized spec/fixtures | 055-057 | P0 | NOT_STARTED | Live integration disabled pending written authorization. |
| 059 | Tel Aviv municipal fines adapter from authorized spec/fixtures | 055-057 | P0 | NOT_STARTED | Keep separate from parking-fine flow. |
| 060 | Version mappings and compatibility checks | 055-059 | P1 | NOT_STARTED | Fail closed on unknown form version. |
| 061 | Manual fallback with draft and official link | 055-060 | P1 | IMPLEMENTED | Draft/manual user browser flow exists; procedure-specific link completeness needs review. |
| 062 | Document legal/authorization requirements | 058-061 | P0 | IN_PROGRESS | Fail-closed feature/authorization gates are implemented; no written authorization is verified. |
| 063 | Audit frontend appeal workflow | 004 | P1 | VERIFIED | Existing page covers upload/review/draft/manual submission; inspect accessibility. |
| 064 | Connect upload to canonical extraction API | 063 | P1 | IMPLEMENTED | Existing API flow appears connected; verify tests/build. |
| 065 | Show field provenance/confidence | 012, 063 | P1 | TESTED | UI labels model score as uncalibrated and distinguishes its provenance; frontend tests pass, production build pending. |
| 066 | Collect missing facts and evidence | 021, 063 | P1 | IMPLEMENTED | Current grounds/facts/evidence inputs exist; dynamic questions pending. |
| 067 | Generate/edit/approve drafts | 022, 063 | P1 | IMPLEMENTED | Hash-bound draft approval exists; verify end-to-end UI tests. |
| 068 | Show browser preparation/session status | 046, 063 | P2 | NOT_STARTED | No server browser-session model exists. |
| 069 | Human takeover/resume UI | 050-052, 063 | P2 | NOT_STARTED | Do not show progress without durable backend state. |
| 070 | Final review and explicit submission confirmation UI | 045, 063 | P0 | IMPLEMENTED | User submits manually and reports confirmation; no automated submit. |
| 071 | Accessible RTL, responsive failure recovery | 063-070 | P1 | IN_PROGRESS | Existing UI uses Hebrew/RTL; audit keyboard and failures. |
| 072 | Threat model complete workflow | 025-071 | P0 | NOT_STARTED | Include listed IDOR, SSRF, prompt injection and submission threats. |
| 073 | Auth, authorization and per-appeal ownership | 029, 072 | P0 | IMPLEMENTED | Existing auth/ownership coverage; re-run and expand regression suite. |
| 074 | Encryption in transit and at rest | 027-028, 072 | P0 | IN_PROGRESS | DB file encryption exists; S3 and deployment TLS evidence missing. |
| 075 | Redact sensitive logs/traces/artifacts | 072 | P0 | NOT_STARTED | Audit API exceptions, provider logs, screenshots and tracing. |
| 076 | Secure upload and malware/file access | 028, 072 | P0 | IN_PROGRESS | Signature/size/ownership checks exist; scanning/quarantine missing. |
| 077 | Isolate browser worker and restrict egress | 037, 046, 072 | P0 | NOT_STARTED | Allowlist only authorized destinations; SSRF protections required. |
| 078 | Consent, retention and privacy workflow | 031, 072 | P0 | IN_PROGRESS | 90-day purge exists; consent/provider retention review incomplete. |
| 079 | Security regression testing | 072-078 | P0 | NOT_STARTED | Only owned or explicitly authorized staging systems. |
| 080 | Backend unit tests | 007-079 | P1 | IN_PROGRESS | Extraction tests 24 passed/2 skipped; database-backed appeal API tests blocked by container I/O. |
| 081 | API contract/integration tests | 025-079 | P1 | IN_PROGRESS | Existing API tests use service fixtures; local disposable Postgres did not complete fixture setup. |
| 082 | Browser E2E tests against synthetic app | 033-045 | P1 | IN_PROGRESS | Demo form and local Playwright test exist; browser availability pending. |
| 083 | Frontend tests | 063-071 | P1 | TESTED | Full Vitest: 18 files/97 tests passed; final AppealsPage run: 5 passed; build passed. |
| 084 | Queue delivery and idempotency tests | 092 | P2 | NOT_STARTED | No queue provider found. |
| 085 | Multi-user concurrency and browser isolation | 046-054 | P0 | NOT_STARTED | No shared browser worker currently. |
| 086 | Failure injection and recovery | 044, 052-054, 084 | P1 | NOT_STARTED | Include unknown submission outcome without retry. |
| 087 | Performance/resource benchmarks | 034-037, 046 | P2 | NOT_STARTED | Measure before sizing cloud resources. |
| 088 | Add required CI checks | 080-087 | P1 | IN_PROGRESS | CI exists; inspect failing current workflow and ensure no weakening. |
| 089 | Audit AWS resources/config/IAM | 001, 088 | P0 | NOT_STARTED | Read-only inventory first; do not provision. |
| 090 | Environment-independent provider config | 027, 089 | P1 | NOT_STARTED | Current config has extraction/file settings only. |
| 091 | Verify private development S3 integration | 090 | P2 | NOT_STARTED | Requires dedicated bucket and explicit credentials/authorization. |
| 092 | Optional SQS queue and DLQ | 046, 089-090 | P2 | NOT_STARTED | Only after durable state/idempotency design. |
| 093 | Reproducible Playwright container | 035, 037 | P2 | NOT_STARTED | Pin package and browser; multi-arch build check. |
| 094 | Isolated browser-worker deployment decision | 087, 089, 093 | P2 | NOT_STARTED | Compare existing EC2 with ECS on evidence and cost. |
| 095 | Secrets, logging, health and deployment safeguards | 072, 089-094 | P0 | IN_PROGRESS | Existing env/deploy files; appeal worker controls absent. |
| 096 | Staging smoke and rollback procedure | 089-095 | P1 | NOT_STARTED | No staging integration executed. |
| 097 | Metrics and operational monitoring | 046, 088-096 | P2 | NOT_STARTED | Define metrics first; do not fabricate values. |
| 098 | Failure and incident runbooks | 072, 086, 095-097 | P1 | NOT_STARTED | Include unknown remote submission outcome. |
| 099 | Architecture/API/data/deployment docs | 006, 025-098 | P1 | IN_PROGRESS | This audit is initial architecture documentation; expand per subsystem. |
| 100 | Evidence-based release readiness assessment | 005, 062, 079, 088, 096-099 | P0 | IN_PROGRESS | Live authorization and baseline results remain unresolved. |

## First implementation sequence

1. Finish task 005 baseline commands and reconcile upstream CI failures.
2. Complete extraction and confidence provenance (012), factual safety checks (023), and
   procedure registry/source review (018), each with synthetic regression tests.
3. Add append-only audit/status history and verified deletion behavior (030-032).
4. Define municipality adapter contracts and fail-closed production authorization gates (055-062).
5. Build isolated synthetic browser workflow and same-session takeover only after threat model,
   state, ownership and crash semantics are agreed (046-054).
6. Add cloud providers only after AWS inventory and cost/reliability comparison (089-096).

Municipal production automation and final submission remain disabled. Any live adapter requires
written authorization, verified form behavior, security review and permitted test access. No
production deployment or cloud provisioning is included in this work.
