# Host marketplace progress

2026-12-06 Phase 0: audit and design in progress on `codex/host-marketplace-phase0`, based on main `3a901ddb`. Existing user changes in the primary worktree are untouched. No marketplace product code changed, no schema migration, no deployment, no merge.

Observed blockers for public release: immediate driver booking, mock-paid payment, declaration-only listing eligibility, absent human conversation/requests, absent driver-wide overlap guard and hold exclusion. These are implementation findings, not completed features.

Review: pending independent agent review. CI: pending exact-head run. Baseline marketplace pytest was attempted with the default local connection and failed during setup with PostgreSQL `InvalidPasswordError`; a dedicated disposable pgvector container on port 55438 was started, but its initialization was not ready when the retry failed with `ConnectionError: unexpected connection_lost() call`. No marketplace test result is claimed. Ruff check passed. Ruff format check failed on one pre-existing line in `tests/appeals_service/test_extraction.py` outside this PR. Repository-wide Hebrew code-point scan found 9 pre-existing files; none are in this documentation increment. Next code PR: verified host onboarding and draft publication gate, after this design is reviewed.
