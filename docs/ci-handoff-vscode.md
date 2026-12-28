# Just4Park CI/CD handoff (for VS Code / Claude Code)

Repo: `/Users/alon/just4park`. Work only on branch `devloper`.
Branch policy: `devloper` = development; `main-1` = official release; `main1` and `main` = historical, never use.
Rules: no new branches, no force-push, no merge to `main-1` or deploy without owner approval, no commits/push without owner approval.

## Verified locally (2026-12-22)
- ruff check, ruff format --check, mypy services/: pass
- frontend: npm ci, lint, test (395 passed, 7 skipped), build: pass
- Playwright chromium: search-v2 (5 passed), voice-search (3 passed)
- Throwaway pgvector DB (CI mirror): alembic upgrade head, alembic check, schema compatibility: pass
- Full pytest: 1497 passed, 9 failed, 4 skipped. All 9 are local-environment effects:
  - 6 `test_golden_live`: invalid ANTHROPIC_API_KEY in local .env (CI has none, so they skip and are in --allow-skip)
  - 2 tests: caused by custom DB port 55440 (CI uses 5432)
  - 1 `test_compose_runtime_config`: local .env sets COMPOSE_FILE/COMPOSE_PROFILES; pass with `COMPOSE_FILE=docker-compose.yml:docker-compose.override.yml COMPOSE_PROFILES=`
- Not run locally: `scripts/db/ci_rds_upgrade_rehearsal.sh` (needs psql), YOLO test (needs ultralytics)

## Uncommitted CI edits (awaiting owner review)
- `.github/workflows/ci.yml`: E2E job uses `--reporter=github,html` and uploads playwright-report/test-results on failure
- `.github/workflows/integration-verification.yml`: adds `e2e/voice-search.spec.ts` to the offline Chromium journeys
- `frontend/.gitignore`: ignores `playwright-report/`

## Open items
1. Owner: review and approve commit of the above together with the voice-search work.
2. Merge `origin/main-1` (PR #119 merge commit) into `devloper`, test, then open PR devloper -> main-1.
3. Admin: change GitHub default branch from `main1` to `main-1`; add branch protection on `main-1`.
4. Deployment blocker to verify in GitHub settings: repo variable `EC2_DEPLOY_ENABLED` and secrets EC2_HOST, EC2_USER, EC2_SSH_KEY, EC2_KNOWN_HOSTS. Do not fake them.
5. Inspect the actual failing GitHub Actions logs (gh/GitHub connector not authenticated here).

## Ready-to-paste prompt
Continue the Just4Park CI/CD work on `devloper` following docs/ci-handoff-vscode.md. First verify pwd, branch and `git status`. Do not discard local changes. Fetch the failing GitHub Actions run logs, map each failure to a root cause, and propose fixes before editing. Do not weaken or remove tests, do not fake secrets, do not commit, push, merge or deploy without owner approval.
