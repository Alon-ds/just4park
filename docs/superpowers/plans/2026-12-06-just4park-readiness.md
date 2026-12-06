# Just4Park Repository and Appeals Readiness Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reconcile the live repository, fix verified baseline defects, and establish a secure, tested local appeals workflow with evidence-based cloud and municipality readiness gates.

**Architecture:** Preserve current services and APIs wherever possible. Work first from current remote evidence, then make small backend, frontend, and browser-worker changes only after their existing paths and ownership are understood. Production municipality automation, final submission, deployment, and paid infrastructure remain disabled unless separately authorized.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy async, Alembic, PostgreSQL 16 + pgvector, React/Vite, Vitest, Playwright, Docker Compose, GitHub Actions, AWS CLI/MCP for read-only inspection only.

**Spec:** User-provided Just4Park repository audit and appeals automation/cloud readiness specification (pasted attachment in this conversation).

## Global Constraints

- Keep source code, tests, configuration, prompts, and documentation English-only; localized UI strings may use Unicode escapes.
- Preserve manual appeal submission and vehicle-counting privacy boundaries.
- Never weaken production-default secrets or enable municipal automation/final submission by default.
- Do not reset, clean, force-push, merge, deploy, provision resources, modify IAM, or perform destructive historical-data operations.
- Use isolated disposable PostgreSQL databases for migration and integration tests.
- Do not bypass CAPTCHA or automate live municipal submissions.
- Run repository-required Ruff checks before every push; do not merge without owner authorization and independent review.

## Review Focus

- Unknown or stale tariff evidence must remain unavailable rather than produce a fabricated numeric total; pin with server-side pricing tests.
- Missing/ambiguous legal deadlines and non-parking fine types must route to review without invented procedural statements; pin with rules and drafting tests.
- Cross-user appeal, document, and browser-session identifiers must fail authorization; pin at service-entry/API boundaries.
- Malformed, oversized, or misleading documents and destinations must fail closed; pin with synthetic adversarial fixtures.
- Browser interruption, human verification, session expiry, and uncertain submission must stop safely and retain manual fallback; pin with simulator tests.

---

### Task 1: Repository synchronization and evidence baseline (NEXT-001)

**Files:**
- Create: `docs/audits/just4park-execution-2026-12-06.md`
- Read: `AGENTS.md`, `docs/engineering/WORKFLOW.md`, `docs/engineering/BACKLOG.md`, GitHub issue #59, current PRs and workflow runs.

- [x] Capture branch, HEAD, worktree, status, remote divergence, open PR heads, dependencies, overlap, and exact-head CI evidence.
- [x] Verify issue claims and preserve all worktree and branch contents.
- [x] Record confirmed, disproven, and unverified audit findings with source SHAs and commands.
- [x] Run a repository-wide Hebrew code-point scan and document the result.

### Task 2: Pricing failure reproduction and reconciliation (NEXT-003/NEXT-004)

**Files:**
- Modify only the canonical pricing route/registry and focused pricing tests after selecting the owner branch.
- Test: `tests/public_lots_service/test_pricing.py` and relevant API integration tests.

- [ ] Reproduce the reported `expected 3750 / actual 0` result against a disposable PostgreSQL database on current `main`.
- [ ] Trace the fixture, server tariff resolution, provenance, billing units, date boundaries, and free-parking classification to the source of the value.
- [ ] Compare #53/#55/#57 and document the non-destructive dependency/rebase plan for #56/#58; do not merge or rewrite history.
- [ ] Add regression cases for the confirmed defect and fail-closed unknown tariff behavior.
- [ ] Run focused pricing tests, Ruff, type checks, and the repository baseline where feasible.

### Task 3: Appeals current-state audit and storage/auth review (NEXT-037/NEXT-047)

**Files:** existing `services/appeals_service/`, `services/shared/models/appeal.py`, `services/shared/schemas/appeal.py`, `frontend/src/pages/AppealsPage.tsx`, `scripts/appeal_autofill.py`, `tests/appeals_service/`.

- [ ] Map upload-to-draft, approval-to-autofill, package generation/consumption, state transitions, ownership, providers, migrations, and deployment paths.
- [ ] Classify each capability as working, partial, unverified, missing, blocked, or requiring authorization using executable evidence.
- [ ] Audit deadlines, fine categories, claims in draft text, document validation, sensitive DOM injection, URL/origin checks, and approval invalidation.
- [ ] Add focused regression tests for confirmed correctness or security defects before changing implementation.
- [ ] Preserve manual submission and keep live municipality automation disabled.

### Task 4: Extraction and grounded draft correctness (NEXT-039/NEXT-041/NEXT-042/NEXT-043)

**Files:** existing extraction, rules, drafting, corpus, schemas, and their tests; add files only for justified provider or registry boundaries.

- [ ] Verify provider configuration, timeouts, failure handling, and structured extraction contract using synthetic fixtures.
- [ ] Integrate only existing OCR code whose provenance, dependencies, and Hebrew behavior are verified.
- [ ] Add verified, versioned procedure metadata with source URL, jurisdiction, effective dates, and unknown-deadline abstention.
- [ ] Preserve deterministic drafting fallback; ensure generated text distinguishes confirmed facts, user claims, and proposed arguments.
- [ ] Test unsupported fine types, late/unknown dates, prompt injection, conflicting claims, and provider failure.

### Task 5: Managed synthetic browser workflow (NEXT-044)

**Files:** existing autofill code and `services/appeals_service/static/demo_form.html`; add isolated browser manager/worker components only when their ownership model is defined.

- [ ] Refactor browser lifecycle, exact field mappings, validation, cancellation, and state detection into testable components.
- [ ] Extend the local synthetic simulator for request selection, multi-step fields, documents, declarations, review, human checkpoint, expiry, and failures.
- [ ] Add local visible Chromium Playwright coverage; fail the dedicated browser job if Playwright is unavailable.
- [ ] Enforce same-user ownership, one controller at a time, scoped takeover, human-only CAPTCHA, and same-session continuation.
- [ ] Never click a live final-submit control; preserve a manual submission route.

### Task 6: Frontend/API integration and storage integrity (NEXT-044/NEXT-046)

**Files:** existing appeals routes, schemas, models, migrations, and `frontend/src/pages/AppealsPage.tsx`.

- [ ] Align UI states with durable backend session/job states and preserve current upload/review/manual paths.
- [ ] Add migrations only for demonstrated durable workflow metadata and test them against a disposable PostgreSQL database.
- [ ] Bind approval to the draft hash and material facts; invalidate approval after relevant edits.
- [ ] Represent prepared, filled, user-reported submitted, and independently verified confirmation separately.
- [ ] Exercise upload-to-review with ownership isolation and mocked provider/browser failures.

### Task 7: Cloud readiness and release gates (NEXT-054/NEXT-056/NEXT-057/NEXT-060)

**Files:** deployment/config documentation and the execution tracker; no infrastructure resources.

- [ ] Inspect existing AWS configuration and resources read-only using the approved AWS tooling and required skill.
- [ ] Record Linux worker, browser sandboxing, health/shutdown, secrets, storage, limits, monitoring, rollback, and cost prerequisites.
- [ ] Separate repository stability, local integration, browser/human takeover, security/privacy, staging, commercial authorization, and live municipality gates.
- [ ] Run relevant backend, migration, frontend, and Playwright checks and record exact command, commit, result, skip reason, and remaining blocker.
- [ ] Prepare an independent review package; do not merge, deploy, provision, or activate production automation.
