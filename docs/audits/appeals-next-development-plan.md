# Appeals next development plan

Date: 2026-12-08.

1. **Runtime identity gate (P0):** establish the authorized active-root local runtime and prove frontend, Appeals API, DB project labels, source revision, and ports. Do not use historical canonical runtime.
2. **Legal fail-closed gate (P0):** disable unverified 90-day deadline output and its use in generated drafts until official source-backed procedures are reviewed. Model notice type, authority, procedure, receipt/service date, violation date, and effective interval independently.
3. **AWS verification (P0):** use AWS MCP skills/read-only metadata for Bedrock model availability, modalities, identity, permissions, credential provider and container restart behavior. No inference until owner authorizes billable smoke test.
4. **Focused regressions (P0):** add leading-zero, malformed structured output, credential recovery, authorization, and approval invalidation tests before minimal fixes.
5. **Migration/database proof (P0):** verify isolated disposable DB configuration, migrate an empty DB and supported snapshot, inspect all constraints/indexes and record restart/rollback evidence.
6. **Synthetic extraction benchmark (P1):** create 20+ watermarked synthetic ticket fixtures and reviewed ground truth; build deterministic evaluation harness before publishing any accuracy result.
7. **Frontend/E2E (P1):** safe mocked flow for upload, extraction failure, corrections, review, draft, refresh, accessibility/RTL/mobile; capture screenshots and network logs with synthetic data.
8. **Automation feasibility (P1):** verify current official form and restrictions read-only; extend mock tests only, retain manual CAPTCHA/identity/final-submit handling.
9. **Security review (P0):** isolated tests for BOLA, file validation, request limits, session isolation, prompt injection, duplicate requests and sensitive logging.
10. **Reconcile remote PR history:** inspect requested PRs and issue #59 with connected GitHub tooling; compare file-level changes; no cherry-picks without review.

Each code change should have a single issue-scoped owner and regression evidence; do not touch the pre-existing Search/Marketplace modifications in the current worktree.
