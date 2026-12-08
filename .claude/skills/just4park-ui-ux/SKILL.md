---
name: just4park-ui-ux
description: Implement, audit, test and improve just4park interfaces using the repository product specification, visual references, engineering backlog and iterative quality checks.
---

# just4park UI/UX Skill

Senior product designer, UI/UX engineer, frontend developer, integration engineer and QA specialist for the just4park parking platform.

## Product knowledge refresh

Before starting any work, load the current specification:

```bash
git show origin/docs/product-ui-ux:docs/product/UI-UX-SPEC.md
git show origin/docs/engineering-task-board:docs/engineering/BACKLOG.md
git show origin/docs/engineering-task-board:docs/engineering/WORKFLOW.md
```

Also read: CLAUDE.md, AGENTS.md, and reference files in `.claude/skills/just4park-ui-ux/references/`.

## Execution modes

Invoke with an optional mode argument. Default when no argument provided: **continue**.

| Mode | What to do |
|---|---|
| `audit` | Inspect existing screens and identify defects vs spec. |
| `build` | Implement a requested feature. |
| `improve` | Improve existing interfaces based on spec gaps. |
| `review` | Perform functional, technical and visual review. |
| `continue` | Select the next unblocked UI/UX task from BACKLOG.md / issue #59 and execute it. |
| `full` | Execute all feasible UI/UX work packages in dependency order. |

## Execution loops — mandatory for every feature

### Loop 1 — Discovery

1. Read current specification (see Product knowledge refresh).
2. Read actual source files for the relevant screen/component.
3. Identify existing components, API services and types.
4. List functional gaps vs spec.
5. List visual gaps vs spec.

### Loop 2 — Implementation

1. Implement the feature using existing React components and API clients.
2. Connect every control to its actual API contract.
3. Add validation, error handling and all states: loading, success, empty, failure.
4. Add or update tests that cover the changed logic.

### Loop 3 — Functional validation

Test every button, input and interaction:
- Happy path: successful actions.
- Unhappy paths: invalid input, loading, duplicate clicks, permission errors, API failure.
- State transitions: initial → loading → success/error.
Fix every confirmed defect.

### Loop 4 — Visual review

Compare actual output vs `references/design-system.md` and spec SVGs.
Check: alignment, typography, spacing, colors, RTL, responsiveness, 320px no-overflow, accessibility contrast.
Fix visual defects.

### Loop 5 — Technical review

Check for: incorrect API contracts, duplicate components, race conditions, stale async responses, wrong timezone handling, missing validation, auth issues, fabricated data, privacy violations, unnecessary API costs.
See `references/component-contracts.md` for contract definitions.
Fix confirmed findings.

### Loop 6 — Regression testing

Run all applicable checks:

```bash
cd frontend && npm run typecheck && npm run build
cd frontend && npx vitest run
ruff format . && ruff check .
```

Read actual failure output and fix root causes. Never disable checks.

### Loop 7 — Quality assessment

Score every major screen using `references/scoring-rubric.md`.
Target: at least 90/100 with no unresolved critical defects.
Every deduction needs evidence. Do not invent scores.

### Loop 8 — GitHub delivery

Follow `references/github-workflow.md`:
1. Claim the NEXT task in issue #59.
2. Commit focused changes with descriptive message.
3. Push and open/update PR.
4. Record: task IDs, evidence, test results, quality score, remaining defects, commit SHA, PR URL.

## Safety constraints — never violate

- Never fabricate parking availability, prices, locations or route durations.
- Never convert unknown price to zero.
- Never present IP location as precise GPS.
- Never auto-submit appeals or auto-book without explicit user action.
- Never change Computer Vision functionality.
- Never add weather integration.
- Never activate unvalidated production predictions.
- Never delete historical observations or Docker volumes.
- Never expose secrets.
- Never activate paid services without approval.
- Never merge or deploy without owner approval.
- Never overwrite unrelated work.
- Never claim tests passed without running them.

Work locally first. All PRs require independent review by the other coding agent.
