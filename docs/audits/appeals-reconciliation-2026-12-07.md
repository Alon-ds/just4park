# Appeals reconciliation record — 2026-12-07

## Scope and baseline

This branch is based on `integration/canonical-5199` at `0459f37caf16b785daf45246cfc889afe9061e60`. Work was performed in an isolated worktree. The running canonical checkout and port 5199 were left untouched.

The procedure-engine branch was inspected at `b4a93a9856646499549f518b2c5979617f62c862`; PR #103 was inspected at `52d198792b740743ac3b4e10380087208e4ce804`. Both shared the 0459f37c ancestor. The procedure-engine diff had 36 files, including booking and marketplace work. Its feature-only migration `7e3a9c5d1b2f` and unrelated marketplace/booking implementation were excluded.

## Reconciliation matrix

| Concern | PR #103 remediation | Procedure engine | Reconciled branch |
| --- | --- | --- | --- |
| Classification | Deterministic status, evidence, conflict and confirmation result | Overlapping procedure-oriented classification persistence | Retain PR #103 classifier and persist its result in the canonical Appeal model; no duplicate classification JSON model |
| Authority | Exact/alias resolution and municipal source context | Overlapping authority/procedure records | Keep exact input/alias resolution; persist resolved key/status; unresolved authority remains explicit |
| Legal sources | Registry distinguishes verified and unverified materials | Procedure source/catalog records and procedure rules | Retain registry definitions and version marker. Unverified procedures are not selected. Registry is not yet wired into all review/draft claims, so this area is incomplete |
| Procedures | No complete executable procedure selection | Procedure engine with deadline calculations | Do not retain unsafe procedure activation: it used issue/violation date fallbacks and included unverified rules. No procedure is selected in this branch; procedure API currently returns null |
| Deadlines | Existing schema expected a known deadline | Nullable unknown output, but fallback behavior was unsafe | Change backend and frontend contract to nullable deadline/days plus `unknown`; calculate only from confirmed receipt date; ask for receipt date when missing |
| Questionnaire | Existing drafting review questionnaire | Procedure questionnaire additions | Keep canonical questionnaire workflow, which is called during review and now requests receipt date. No unverified procedure questionnaire was activated |
| Draft invalidation | No complete obsolescence behavior | Procedure integration invalidation | Mark prior drafts obsolete when facts/answers change, preserving historical rows |
| Unrelated changes | No marketplace scope | Includes marketplace, booking and migration changes | Excluded |

## Migration safety report

Local read-only inspection covered all databases in the five accessible PostgreSQL clusters. Neither `b8f4a2c1d9e3` nor `a2b3c4d5e6f7` appeared in any Alembic version table, and no accessible database had `appeals.user_corrections` before this work. The active local canonical database remained at `a4c2e1d8f907` and was not modified. This audit does not establish state in inaccessible cloud or production databases.

The two competing feature migrations are superseded by `f7c2e9a10b34_appeals_reconciliation.py`, parented to canonical head `a4c2e1d8f907`. It introspects the existing schema and adds only missing nullable columns, retaining an existing `user_corrections` column/value. It does not add another classification model or import the procedure branch's marketplace/booking migration. Downgrade is intentionally a no-op to avoid deleting appeal or correction history.

Migration verification used a dedicated PostgreSQL 16/pgvector container with no mounts and loopback-only port 55447. The exact disposable database identity was checked before fixture operations. Upgrade from empty through canonical ancestors and this migration passed; a synthetic preexisting appeal and correction value survived; the existing correction column was not duplicated; `alembic check` reported no pending operations; downgrade/upgrade preserved the correction value. The canonical ancestors themselves include the repository's existing marketplace schema migration.

## Known incomplete integration

This branch is not ready to integrate as a complete appeals procedure engine. It does not select an applicable verified procedure, persist a selected procedure/source version, expose a non-null procedure, or route procedure-specific questionnaire answers through a selected procedure. The legal source registry is not yet the enforced source for every deadline or draft claim. Classification requiring confirmation is represented in persisted status but lacks a complete user confirmation API flow. These gaps require implementation and review before an approval verdict.

## Verification record

- Appeals backend suite: 82 passed, 3 skipped on isolated PostgreSQL.
- Full backend suite: 787 passed, 10 skipped on isolated PostgreSQL.
- PostgreSQL migration roundtrip and existing-record/correction preservation: passed.
- Targeted mypy for appeals, shared appeal model/schema, and appeals tests: passed (23 files).
- Full mypy: blocked by 109 preexisting errors in 16 other files.
- Ruff check: passed. Ruff format check: passed.
- Frontend appeals tests: 6 passed. Full frontend tests: 229 passed. Production build passed. Frontend lint passed with 3 existing SearchPage ref warnings.
- CI on the final commit has not run yet.
- The repository-wide Hebrew code-point scan found a preexisting Hebrew audit report at `docs/audits/final-release-report.md`; it was left untouched to preserve the historical report. New classifier Hebrew literals were encoded as Unicode escapes. Thus the baseline-wide scan is not clean.
