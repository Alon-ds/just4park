# Development instructions

## Active workspace and branch

- `main-1` is the owner's sole stable release branch and the only authorized promotion target. `main` is historical; never push, merge, sync or deploy from it. GitHub's default-branch setting is separate and must point to `main-1` once an administrator configures it.
- All release PRs use base `main-1` and head `devloper`. Preserve both branches, require exact-head CI and owner approval before promotion; never force-push. If the two branches diverge, reconcile on `devloper` and test the resulting commit before promotion.

- Owner's only active local checkout: `/Users/alon/just4park` (`~/just4park`).
- Active development branch: `devloper`. Before changing files, verify the repository root, current branch and working-tree status. Do not create additional branches or worktrees.
- Claude, Codex and other agents must use this checkout for all owner-local development, testing, Docker, AWS, frontend and backend work. On other machines or remote CI, use the actual checkout root; never hardcode the owner's absolute path into application code.
- `just4park-canonical-5199` and `integration/canonical-5199` are historical only. Do not start, edit, merge, delete or use them as runtime targets. Historical documents may retain their original references.
- Coordinate shared work in issue #59. Do not overwrite another agent's changes, force-push, merge to `main-1` or deploy without the owner's approval.

## Runtime

- Use Compose from the active root; verify Compose project, container labels, source revision and ports before restarting anything.
- Default frontend port is 5173; backend ports 8001–8006; PostgreSQL host port 5433. Do not silently redirect to an old runtime. Do not delete persistent volumes or stop unrelated stacks.
- Keep local configuration and secrets out of Git. Validate AWS host authentication and container authentication separately; never reuse old workspace-specific mounts or assume a profile is valid based on its name.
- Keep paid AWS calls and gated features opt-in; verify actual end-to-end results before claiming a feature works.
- Run relevant tests before pushing to devloper. Report blockers and actual test evidence. The owner approves promotion to `main-1`.
