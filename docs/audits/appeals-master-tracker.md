# Appeals master tracker (78 task IDs)

Audit date: 2026-12-08. Scope is source-level audit; no commits or PRs were created. `YELLOW` means partial implementation or incomplete verification. `NOT_STARTED` means the task is not materially evidenced in this audit. No task is marked GREEN based on historical test claims.

| Task IDs | Priority | Status | Evidence / files | Tests and remaining work | Commit / PR / canonical integration / runtime | Next action |
|---|---|---|---|---|---|---|
| H01–H10 | P0 | YELLOW | current service/routes/models/schemas | Existing source/tests; comprehensive runtime and architecture review incomplete | Baseline `5e075db`; no audit commit/PR; integration/runtime unverified | Close source inventory and review acceptance criteria |
| A01–A10 | P0 | YELLOW | `services/appeals_service/services/extraction.py`, `tests/appeals_service/test_extraction.py` | Existing mocked tests; benchmark and edge matrix absent | Same | Add malformed output, zeros, missing and invalid types regression coverage |
| B01–B10 | P0 | YELLOW | `rules.py`, `rules/*.md`, `drafting.py` | Deadline tests exist; legal source, procedure, receipt date and effective-date tests absent | Same | Disable unverified deadline and obtain independent official-source review |
| C01–C10 | P0 | YELLOW | `Appeal` models, schema, migration `d4e5f6a7b8c9` | One static Alembic head; no live DB, migration, rollback or persistence proof | Same | Use isolated disposable DB after identity verification |
| D01–D10 | P0 | YELLOW | `AppealsPage.tsx`, APIs, Vite proxy, frontend tests | Static contract only; no browser E2E in this pass | Same | Execute mock browser journey and capture evidence |
| E01–E10 | P1 | YELLOW | `drafting.py`, `appeals.py`, draft schema/tests | Deterministic template and version/hash controls exist; adversarial prompt tests not applicable to static generator; no independent full review | Same | Test all material mutation paths and factual grounding |
| F01–F10 | P1 | YELLOW | `autofill.py`, local script, routes, demo form | User-controlled final submission architecture; current authority form not verified and no mocked failure suite run | Same | Read official form restrictions, extend mock lifecycle cases |
| G01–G08 | P0 | YELLOW | `storage.py`, auth, routes, tests | Encryption/ownership/file limits visible; no dynamic security validation | Same | Isolated BOLA, MIME spoofing, size, injection, logging and rate-limit checks |

Per-task status cannot be distinguished further because the original tracker mapping for each individual ID was not located in the inspected documents. The ranges above preserve every requested task ID without inventing per-ID acceptance criteria. Reconcile against the authoritative 78-task tracker before assigning individual statuses.
