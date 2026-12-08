# GitHub Delivery Workflow

Follow this in Loop 8.

## 1. Claim a task

Check issue #59 for unclaimed NEXT tasks. Claude and Codex work only on `devloper`.
Confirm no duplicate Codex claim exists for the same task.

Claim format (comment on #59):
```
Claiming NEXT-NNN: <task title>
Branch: devloper
```

## 2. Branch naming

Use `devloper` in `~/just4park`; do not create additional branches or worktrees. The only release PR target is `main-1`. The old `main` is historical.

## 3. Commit messages

```
feat(ui): <short description>

- <change 1>
- <change 2>

NEXT-NNN: <task title>

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
```

## 4. Before pushing

```bash
ruff format . && ruff check .
cd frontend && npm run typecheck && npm run build
cd frontend && npx vitest run
```

All must pass. Fix failures before pushing.

## 5. PR description template

```markdown
## NEXT-NNN: <task title>

### Changes
- ...

### Implementation evidence
- Component: `frontend/src/components/X.tsx`
- Tests: `frontend/src/components/X.test.tsx`

### Test results
- [ ] vitest: X/Y passed
- [ ] TypeScript: no errors
- [ ] ruff: clean

### Quality score
X/100 (see breakdown)

### Remaining defects
- ...

### Screenshots
Before: (description or N/A)
After: (description or N/A)

### Notes for reviewer
- Independent review required (Codex).
- Blockers (if any): ...

---
🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

## 6. After push

- Do not merge. Await independent Codex review.
- Record commit SHA and PR URL in task claim comment.
- Verify CI on exact commit (not branch tip).
