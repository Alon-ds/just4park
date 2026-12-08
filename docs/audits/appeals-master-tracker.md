# Appeals master tracker (78 task IDs)

Audit date: 2026-12-08. Scope is source-level audit; no commits or PRs were created. `YELLOW` means partial implementation or incomplete verification. `NOT_STARTED` means the task is not materially evidenced in this audit. No task is marked GREEN based on historical test claims.

## Implementation Sprint 01 update (2026-12-09)

At verification, `f071c1f1194155015123ad2acb621210c0a6268f` matched `origin/devloper` with 0/0 divergence. Owner-created commits `92fbfb3` and `bf011c1` were subsequently added locally; current HEAD is `bf011c12b7ac8a2831661893d39df0cc8822b0d1`, while `origin/devloper` remains at `f071c1f`. This session did not rewrite those commits. Appeals changes listed here remain uncommitted at this document revision; unrelated CI and Prediction changes are excluded. No push, merge or deploy occurred.

| Sprint task | Status | Evidence | Remaining work |
|---|---|---|---|
| AP-R01 | YELLOW | 90-day calculation removed; `check_deadline()` returns `None`; deadline omitted from draft body/citations; nullable API and Hebrew unknown UI are present. | Historic populated-row upgrade not tested; no legal rule activated. |
| AP-R02 | YELLOW | Isolated Compose test project `appeals-sprint01-test-235602`, PostgreSQL host port 55461, tmpfs data, limited test role; metadata confirmed project/source root. | No isolated API/frontend containers or source-SHA HTTP gate. |
| AP-R03 | YELLOW | boto3 Session, 5s connect/60s read timeout, adaptive retry bounded to 3 total attempts, expired-token session/client recreation, JSON top-level validation; mocked tests. | No AWS identity/model/permission verification or live inference. |
| AP-R04 | YELLOW | Regression tests for leading zeroes, Hebrew text, wrong field types, invalid JSON/response types and fallback; full Appeals suite passed. | No complete benchmark corpus or all-field synthetic edge matrix. |
| AP-R05 | NOT_STARTED | No synthetic benchmark dataset or harness created. | Build 20+ synthetic watermarked documents and deterministic metrics. |
| AP-R06 | YELLOW | Fresh disposable Alembic upgrade succeeded to `b7c9d1e4f602`; nullable fields inspected; API suite uses isolated PostgreSQL. | No supported populated historical snapshot upgrade/downgrade evidence. |
| AP-R07 | RED | No separate classification engine found in active source; current code has authority normalization and user-selected grounds. | Build only after notice/procedure taxonomy and authoritative legal mappings are verified. |
| AP-R09 | YELLOW | Frontend unit tests pass; tsc, build and ESLint pass; unknown deadline display covered. | Playwright was not run; there is no verified mock-only Appeals browser harness. |
| AP-R10 | YELLOW | Existing API tests cover cross-user access, private files, upload validation and duplicate guards; Appeals suite passes. | Add dedicated prompt-injection/path traversal/logging/rate-limit regressions. |
| AP-R12 | YELLOW | Appeals `98 passed, 3 skipped`; frontend `265 passed`; Ruff, format, mypy, TypeScript, production build and ESLint pass. | Playwright/live AWS unverified. Current-head GitHub CI has failing jobs. |
| AP-R13 | YELLOW | GitHub API read inspected #59, requested PRs and current PR page. Open Appeals PRs #103/#105 target historical `integration/canonical-5199`; local HEAD is ahead of origin by two owner commits at this check. | Repair/recheck CI for the eventual Appeals commit; no release PR created. |
| AP-R14/AP-R15 | YELLOW | Code review performed and evidence recorded; no merge/push/deploy. | Final diff check and local commit of only the Appeals changes. |

| Task IDs | Priority | Status | Evidence / files | Tests and remaining work | Commit / PR / canonical integration / runtime | Next action |
|---|---|---|---|---|---|---|
| H01–H10 | P0 | YELLOW | current service/routes/models/schemas | Existing tests; comprehensive runtime and architecture review incomplete | Audit reference `f071c1f`; current local HEAD `bf011c1`; no sprint PR; runtime partially verified | Close source inventory and review acceptance criteria |
| A01–A10 | P0 | YELLOW | `services/appeals_service/services/extraction.py`, `tests/appeals_service/test_extraction.py` | Added mocked extraction/credential coverage; benchmark and full field matrix absent | Current local HEAD `bf011c1` plus uncommitted Appeals extraction changes | Add remaining per-field date/time/amount validation cases |
| B01–B10 | P0 | YELLOW | `rules.py`, `rules/*.md`, `drafting.py`, Appeals UI | Unverified deadline disabled and regression-tested; independent legal review absent | Deadline fix in `f071c1f`; no legal activation | Obtain official-source and independent legal review before enabling rules |
| C01–C10 | P0 | YELLOW | `Appeal` models, schema, migration `d4e5f6a7b8c9` | One static Alembic head; no live DB, migration, rollback or persistence proof | Same | Use isolated disposable DB after identity verification |
| D01–D10 | P0 | YELLOW | `AppealsPage.tsx`, APIs, Vite proxy, frontend tests | Static contract only; no browser E2E in this pass | Same | Execute mock browser journey and capture evidence |
| E01–E10 | P1 | YELLOW | `drafting.py`, `appeals.py`, draft schema/tests | Deterministic template and version/hash controls exist; adversarial prompt tests not applicable to static generator; no independent full review | Same | Test all material mutation paths and factual grounding |
| F01–F10 | P1 | YELLOW | `autofill.py`, local script, routes, demo form | User-controlled final submission architecture; current authority form not verified and no mocked failure suite run | Same | Read official form restrictions, extend mock lifecycle cases |
| G01–G08 | P0 | YELLOW | `storage.py`, auth, routes, tests | Encryption/ownership/file limits visible; no dynamic security validation | Same | Isolated BOLA, MIME spoofing, size, injection, logging and rate-limit checks |

Per-task status cannot be distinguished further because the original tracker mapping for each individual ID was not located in the inspected documents. The ranges above preserve every requested task ID without inventing per-ID acceptance criteria. Reconcile against the authoritative 78-task tracker before assigning individual statuses.
