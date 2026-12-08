# V4.5 Canonical Marketplace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Execution is by Codex only in the canonical worktree.

**Goal:** Complete the remaining local Just4Park marketplace, data collection, and acceptance work without altering historical data or production safety defaults.

**Architecture:** Keep the existing FastAPI services, SQLAlchemy models, Alembic graph, and Vite app. Add only additive schema/API behavior; use PostgreSQL range constraints for reservations and a storage interface with local development storage for listing media.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy async, Alembic, PostgreSQL 16/pgvector, React, Vite, Vitest, Playwright.

**Spec:** User attachment `JUST4PARK — V4.5 SINGLE-AGENT CANONICAL EXECUTION`.

## Global Constraints

- Work only on `integration/canonical-5199`; no push, remote PR edits, merge, deployment, or historical PostgreSQL writes.
- Keep production booking, provider calls, forecasts, and real payments fail-closed.
- Use `just4park_cp003_auth` or a disposable database on the isolated test cluster only.
- Preserve existing worktrees, local commits, uncommitted changes, and rollback containers.
- Keep source, tests, configuration, and docs English-only; UI Hebrew uses escaped Unicode.

## Review Focus

- Monthly windows must be exactly 30 Asia/Jerusalem calendar days, persisted as UTC half-open ranges.
- Competing approvals must protect both driver and listing intervals, including active holds.
- Failed or expired simulated payments must release only the matching hold and leave adjacent intervals available.
- Draft/paused listing media must remain host-scoped; uploads must be size-limited, content-validated, and metadata-scrubbed.
- GIS provider observation time must remain distinct from fetch time; duplicate polls must not manufacture fresh occupancy.

---

### Task 1: Reconcile local ownership and runtime provenance

**Files:** Create `docs/engineering/V45-LOCAL-RECONCILIATION.md`; update runtime audit only after final runtime state.

- [ ] Compare current #71/#93/#98/#102 heads and patches with canonical HEAD; record integrated, missing, duplicated, and superseded paths.
- [ ] Verify all six proxy targets use the exact canonical image revision and isolated database; retain old containers as rollback.
- [ ] Run authenticated development login and health/API smoke checks through 5199.
- [ ] Commit the reconciliation record locally.

### Task 2: Start canonical GIS polling

**Files:** `scripts/poll_gis.py`, GIS service configuration, focused poller tests; no historical data files.

- [ ] Verify PID 1758 identity, target, logs, and restart mechanism; stop only that confirmed obsolete poller.
- [ ] Start the existing poller on the isolated runtime using the existing internal key and 600-second cadence.
- [ ] Verify two successful cycles, provider/fetch timestamps, lot upserts, observation deduplication, and stale-state semantics.

### Task 3: Protect host approval and holds

**Files:** `services/marketplace_service/services/bookings.py`, booking model/schema/routes, additive Alembic revision, `tests/marketplace_service/test_bookings.py`.

- [ ] Add failing PostgreSQL tests for competing driver/listing approval, duplicate approval, payment failure, hold expiry, late callback, restart recovery, and cross-account rejection.
- [ ] Store hold expiry and use deterministic driver/listing transaction locks plus existing exclusion constraints.
- [ ] Commit a protected hold before simulated payment; confirm or release only that booking in a separate transaction.
- [ ] Keep production default disabled; set the flag only on the isolated local marketplace container after tests pass.

### Task 4: Add monthly rentals

**Files:** listing model/schemas, quote and search services, frontend listing/search types and UI, additive Alembic revision, focused backend/frontend tests.

- [ ] Add a failing test for exact 30-calendar-day intervals in Asia/Jerusalem across a DST transition.
- [ ] Implement monthly price selection, UTC persistence, half-open overlap protection, calendar display, and immutable quote totals.
- [ ] Verify monthly-versus-daily/hourly conflicts and adjacent intervals using independent PostgreSQL sessions.

### Task 5: Add listing media

**Files:** listing media model/schema/routes, local storage service, additive Alembic revision, frontend listing API/card/detail/gallery, tests.

- [ ] Add failing tests for upload ownership, content/MIME mismatch, size limit, ordering, draft privacy, and public active-listing media.
- [ ] Implement UUID storage keys, JPEG/PNG/WebP validation and metadata scrubbing, ordered images, cover selection, and attribution/license metadata.
- [ ] Keep storage behind a protocol so local development storage can later be replaced by S3-compatible storage.

### Task 6: Seed and display eight synthetic demo listings

**Files:** new dedicated seed script and tests, local illustrative assets, listing/calendar UI; do not alter existing seed scripts.

- [ ] Create four fictional hosts and synthetic drivers; use the eight approved IDs, prices, and approximate locations.
- [ ] Add generated/licensed illustrative images and demo-only navigation safeguards.
- [ ] Run the idempotent seed twice and assert exactly eight stable demo listing identities.
- [ ] Search Dizengoff Square and HaTachana; verify prices, image gallery, availability, and details in real-backend Playwright.

### Task 7: Finish search, typing, and full acceptance

**Files:** `frontend/src/pages/SearchPage.tsx` only after the active Vitest run ends; three mypy test files; relevant backend/frontend tests and screenshots.

- [ ] Preserve the current uncommitted SearchPage change and let its active Vitest run finish before editing that file.
- [ ] Resolve all 118 broader mypy findings without ignores or unjustified casts; keep repository CI mypy green.
- [ ] Verify ETA, arrival override, walking, filters, monthly pricing, listing media, freshness, and stale-response behavior.
- [ ] Run full quality gates and real-backend Playwright on the final exact SHA; capture actual local screenshots for implemented flows.
- [ ] Record skips, concurrency rows, GIS cycles, migration head, image provenance, and remaining blockers.
