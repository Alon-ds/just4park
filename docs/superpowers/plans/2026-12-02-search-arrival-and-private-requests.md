# Search Arrival and Private Requests Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver address based search with traffic aware arrival and host approved private parking requests.

**Architecture:** Add a provider boundary for Places and Routes, keeping API keys on the server. Add request, conversation, and calendar block tables in the marketplace service; confirmed bookings remain the reservation authority.

**Tech Stack:** React, TypeScript, FastAPI, SQLAlchemy async, PostgreSQL, Alembic, HTTPX.

**Spec:** `docs/superpowers/specs/2026-12-02-search-arrival-and-private-requests-design.md`

## Global Constraints

- Source, tests, configuration, prompts, and documentation contain English text only; scan for Hebrew code points.
- Preserve production default environment guards and CV isolation.
- External paid API activation needs explicit user approval after pricing and restrictions are verified.
- Do not show a real payment until a real provider confirms it.

## Review Focus

- Geolocation denied: manual origin works.
- Provider timeout: arrival remains editable and search works.
- DST boundary: arrival and exit round trip through UTC correctly.
- Concurrent host approvals: only one overlapping booking succeeds.
- Payment failure after approval: reservation and payment state are explicit and recoverable.

---

### Task 1: Address and route contract

**Files:** Create `services/public_lots_service/services/navigation_provider.py`; add routes and schemas under `services/public_lots_service`; test in `tests/public_lots_service/test_navigation.py`.

**Interfaces:** Places candidates include provider ID, address, latitude, longitude. Route result includes origin, destination, departure UTC, duration seconds, arrival UTC, and provider timestamp.

- [ ] Test successful address resolution, denied or missing origin, provider timeout, and no invented duration.
- [ ] Implement server side Places and Routes client with bounded timeout, restricted key configuration, and typed FastAPI response.
- [ ] Run targeted route tests and type checks; commit.

### Task 2: Search page arrival

**Files:** Modify `frontend/src/pages/SearchPage.tsx`, API client, localized labels, and `SearchPage.test.tsx`.

**Interfaces:** Use Task 1 candidate and route contracts. Manual arrival override takes precedence until the user explicitly recalculates.

- [ ] Test address selection, landmark selection, geolocation denial, ETA fill, manual override, route refresh, and DST conversion.
- [ ] Implement origin and destination controls, route status, editable arrival and exit inputs, and existing search filters.
- [ ] Run frontend lint, vitest, typecheck, and build; commit.

### Task 3: Separate request and calendar tables

**Files:** Create Alembic migration, marketplace models and schemas, and integration tests.

**Interfaces:** Request has listing, driver, UTC interval, created timestamp, status, quoted amount and quote version. Block has listing, UTC interval, and owner. Message has request, sender, body, created timestamp.

- [ ] Test migration upgrade, downgrade, reupgrade on disposable PostgreSQL and unchanged unrelated tables.
- [ ] Add tables, indexes, ownership constraints, and request state transitions without CASCADE.
- [ ] Run Alembic consistency and integration tests; commit.

### Task 4: Host request workflow

**Files:** Add marketplace request routes and services; test in `tests/marketplace_service/test_requests.py`.

**Interfaces:** Driver creates and cancels requests; host lists in creation order, opens chat, blocks time, declines, and approves. Approval creates a confirmed booking under a listing lock and rechecks overlap.

- [ ] Test permissions, chronological ordering, block conflict, overlapping approvals, duplicate retries, conversation access, and competing request updates.
- [ ] Implement routes through normal FastAPI service entry points and transactional approval.
- [ ] Run marketplace and PostgreSQL integration tests; commit.

### Task 5: Driver and host screens

**Files:** Add request/calendar/chat views under `frontend/src/pages` and link from search and bookings.

**Interfaces:** Request status and messages come from Task 4. The driver sees pending, approved, declined, and unavailable states; host sees ordered requests and calendar.

- [ ] Test request creation, host approval, rejection, notifications, vehicle size filter, and availability calendar.
- [ ] Implement views with polling or explicit refresh and accessible status text; commit.

### Task 6: Payment boundary and final verification

**Files:** Modify marketplace payment integration only after choosing a real provider; add payment state tests and operational documentation.

- [ ] Verify current payment provider and define post approval capture and failure recovery; never mark mock payment as real.
- [ ] Test capture success, failure, retry, and cancellation refund semantics.
- [ ] Run Ruff, mypy, pytest, PostgreSQL integration, Alembic, frontend lint, vitest, TypeScript, build, and Hebrew scan.
- [ ] Open a small PR for independent review; do not merge it.
