# just4park - agent execution and handoff

## Single source of truth

- Canonical scope and acceptance criteria: [BACKLOG.md](BACKLOG.md), NEXT-001 through NEXT-060. Earlier task IDs (T, S2, GEO, LOC, PRICE, RANK, PERSONAL, INT, MVP, DS) are aliases and evidence; reconcile them, do not double-count them.
- Live coordination, claims, status and checkpoint comments: [GitHub issue #59](https://github.com/Alon-ds/just4park/issues/59).
- Existing execution-plan.md, previous PRs, commits, tests and CI are historical evidence. Preserve them; do not replace the entire tracker with a single sprint report.
- Active branch policy: work only in `devloper` in the owner's checkout `~/just4park`. Read the active documents from the current checkout or `origin/devloper`; `origin/main1` contains the approved release. The legacy `main1`, the old `main` and canonical integration branches are historical. Never switch or reset an active coding checkout merely to read documentation.

## Session start

1. Read repository AGENTS.md or CLAUDE.md and relevant repo skills. Fetch remotes without changing the working tree. Read the current canonical backlog and the latest issue #59 body and comments.
2. Inspect git status, worktrees, open PRs, exact heads, CI, and any earlier implementation for the task. Verify evidence; a status or PR description alone is not proof.
3. Select the highest-priority unblocked task with satisfied dependencies. Prefer fixing existing PRs to duplicating implementations. Check claims and overlapping file paths. Claim one task or tightly related work package by posting a comment on #59, including agent, role, UTC timestamp, task IDs, intended files and branch/PR. Refresh comments and check for conflicting claims before editing. This is a coordination convention, not an atomic lock; if concurrent claims overlap, stop that task and let the human coordinator resolve them. Never force-push, reset, or overwrite another agent's work.
4. Work only on `devloper` in the active checkout. Do not create agent branches or worktrees. Release PRs target `main1` from `devloper`. Implement, add tests, run pinned tools, remediate issues and push a focused change. Verify exact-head CI. Self-checking is not independent review; the other agent reviews using the repo's mutual-review rules.
5. Post a checkpoint comment immediately after a completed task, when blocked, or before ending a session. Continue to the next independent task without waiting for routine implementation approval. Do not claim merged/verified until actual merge/acceptance evidence exists. Owner approval required for merge, deployment, new paid resources, destructive operations or production model activation.

## Status meanings

| Status | Evidence required |
| --- | --- |
| TODO | Acceptance not yet demonstrated; may have partial existing code. |
| IN_PROGRESS | Active claim and branch with identified scope. |
| IMPLEMENTED | Code exists; verification still outstanding. |
| TESTED | Relevant tests executed and passed on exact commit, with scope and results. |
| REVIEW_REQUIRED | Awaiting review, fresh CI, or outstanding acceptance evidence. |
| BLOCKED | Exact blocker and next independent task; distinguish real missing data, credentials and approvals. |
| MERGED | Actual merge SHA exists; acceptance verification may remain. |
| VERIFIED | All acceptance criteria, applicable CI, independent review, merge and user-flow evidence verified. |

The issue body is a convenient snapshot, not a transactional lock. Append checkpoint comments as the authoritative event log; refresh issue body before any row edit, preserve every other row, and serialize body edits via the coordinator when multiple agents are active. If uncertain, post a comment and leave the body untouched. Only the coordinator reconciles conflicting claims and stale statuses. Never close #59 until the owner accepts final readiness.

## Claim comment (copy template)

```text
CLAIM | NEXT-xxx | Claude/Codex | implementer/reviewer
Time (UTC):
Branch / existing PR:
Planned paths:
Dependencies verified:
Acceptance criteria:
```

## Checkpoint comment (copy template)

```text
CHECKPOINT | NEXT-xxx | Claude/Codex
Time (UTC):
Status:
Root cause / implementation:
Files changed:
Commit SHA:
PR URL:
Tests executed and exact results:
CI URL / exact checked SHA / outcome:
Independent reviewer and findings (or pending):
Acceptance evidence:
Blocker / remaining work:
Next unblocked task:
Claim released or active:
```

No credentials, full connection strings, precise user coordinates, private addresses, raw documents or sensitive logs in the issue, PR, commit or docs.

## Terminal dashboard

Every five tasks and at session end, refresh #59 and actual PR/CI state. Show counts by status, work-package progress, currently claimed tasks, blockers and next five unblocked tasks. Calculate strict overall completion as unique VERIFIED NEXT IDs / 60; report implemented/tested/merged counts separately. Never double-count older aliases or score deferred CV/weather tasks against this scope. If verification is incomplete, say so rather than guessing a percent.

## Initial work order

1. NEXT-001: reconcile actual repository status.
2. NEXT-002: fix #54 frontend regression on latest head; previous green head is evidence, not current proof.
3. NEXT-003 / NEXT-004: consolidate #53/#55/#57 pricing and plan #56/#58 dependencies; preserve nullable prices and verified tariff semantics.
4. NEXT-005 / NEXT-007: review integration and isolated PostgreSQL tests.
5. NEXT-008 through NEXT-018: complete actual local search MVP. NEXT-019 onward can run independently if it does not touch claimed paths.
6. Then personalization, appeals, system quality and release readiness according to BACKLOG.md. Do not activate production forecasts or deploy.

## Short session prompt

Read the canonical engineering backlog and WORKFLOW.md, then read issue #59 and current PRs. Reconcile evidence, claim the next unblocked highest-priority task, implement and test it, post a checkpoint, and continue through feasible tasks. Preserve the two-agent review workflow and all product/safety boundaries. Do not return only a plan.

## Helpful read-only commands

```bash
git fetch origin
git status -sb
git worktree list
gh issue view 59 --comments
gh pr list --state open
gh run list --limit 15
# Active development instructions:
git show origin/devloper:docs/engineering/WORKFLOW.md
git show origin/devloper:docs/engineering/BACKLOG.md
# Approved release instructions:
git show origin/main1:docs/engineering/WORKFLOW.md
git show origin/main1:docs/engineering/BACKLOG.md
```
