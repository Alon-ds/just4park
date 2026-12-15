# Scoped Git staging and commit proposal

This is a proposal only. No `git add`, commit, push, merge or branch change was performed.

## Proposed commit

```text
docs(legal-agent): finalize v1.0 release candidate and team lead handover
```

## Exact intended scope

Stage the following Legal Agent files only:

```text
.agents/skills/israeli-parking-legal-agent/SKILL.md
docs/legal-intelligence/v9.2/README.md
docs/legal-intelligence/v9.2/argument-library.json
docs/legal-intelligence/v9.2/evaluation-and-coverage-audit.md
docs/legal-intelligence/v9.2/hebrew-drafting-standards.md
docs/legal-intelligence/v9.2/proposed-prompt-upgrade-v0.2.md
docs/legal-intelligence/v9.2/prosecutor-cancellation-framework.md
docs/legal-intelligence/v9.2/real-world-appeal-experiences.jsonl
docs/legal-intelligence/v9.2/real-world-appeal-experiences.jsonl.README.md
docs/legal-intelligence/v9.2/source-acquisition-manifest.json
docs/legal-intelligence/v9.2/source-inventory.md
docs/legal-intelligence/v10.0/
```

The `v10.0/` directory includes only the release candidate artifacts listed in `TEAM-LEAD-README.md` and the retained V10 validator/scripts. The nine PDF originals under `v9.2/source-originals/` already belong to the prior research package and should be staged only if they are not already present in the intended V9.2 commit.

## Explicit exclusions

Do not stage any `frontend/`, `services/`, `tests/`, `reports/`, environment, credential, private appeal, screenshot, runtime, database, AWS or Playwright changes. The shared checkout currently contains unrelated in-progress modifications; preserve them for their owners.

## Safe review sequence

```text
git status --short --untracked-files=all
git diff -- <each intended tracked file>
git diff --no-index /dev/null <each intended untracked file>   # for review only
git add -- <the exact paths listed above>
git diff --cached --check
git diff --cached --name-only
git commit -m "docs(legal-agent): finalize v1.0 release candidate and team lead handover"
```

The owner must review the staged file list and authorize the commit. Do not use `git add .` and do not push from this handoff.
