# Host marketplace progress

2026-12-06 Phase 0: audit and design in progress on `codex/host-marketplace-phase0`, based on main `3a901ddb`. Existing user changes in the primary worktree are untouched. No marketplace product code changed, no schema migration, no deployment, no merge.

Observed blockers for public release: immediate driver booking, mock-paid payment, declaration-only listing eligibility, absent human conversation/requests, absent driver-wide overlap guard and hold exclusion. These are implementation findings, not completed features.

Review: pending independent agent review. CI: pending exact-head run. Baseline marketplace pytest was attempted with the default local connection and failed during setup with PostgreSQL `InvalidPasswordError`; a dedicated disposable pgvector container on port 55438 was started, but its initialization was not ready when the retry failed with `ConnectionError: unexpected connection_lost() call`. No marketplace test result is claimed. Ruff check passed. Ruff format check failed on one pre-existing line in `tests/appeals_service/test_extraction.py` outside this PR. Repository-wide Hebrew code-point scan found 9 pre-existing files; none are in this documentation increment. Next code PR: verified host onboarding and draft publication gate, after this design is reviewed.

## 2026-12-06 integration audit update

PR #86 (`091a90f7`) implemented private drafts, then hardened ORM/service defaults and demo seeding. Its latest CI passed 588 backend tests, skipped 10, and passed 98 frontend tests; independent review remains pending. PR #72 (`dbfe5f09`) already implements booking request creation, host approval/decline and expiration; it still confirms on approval and marks mock payment paid, so it is not safe for public booking. PR #55 (`86d0ac9e`) contains pricing fixes but conflicts with current main. PR #87 merged a GIS provenance assumption into main; focused pricing PR #93 corrects that assumption and awaits exact-head CI and independent review. See [reconciliation.md](reconciliation.md) for feature-level choices and migration dependencies.

Local runtime was brought up in an isolated Docker Compose project on 2026-12-06: PostgreSQL, services on ports 8001-8006 and frontend on 5173 returned healthy responses; GIS ingest completed with 94 lots and 94 snapshots; AWS STS identity succeeded. Later the isolated PostgreSQL container repeatedly entered recovery under host load. The CV and GIS poller, then other API services, were stopped to reduce load while testing. This is a local runtime issue, not a claim that any service failed its application tests. No deployment, merge, production tariff activation or public booking release occurred.

Phase 0 remains review required. The booking request branch, draft branch and migration heads must be reconciled in disposable PostgreSQL before integration. Owner approval is still required for merge and deployment.
