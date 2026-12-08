# Just4Park agent instructions

## Engineering task coordination (Claude Code and Codex)

At the beginning of each engineering session, read `docs/engineering/WORKFLOW.md`, `docs/engineering/BACKLOG.md`, and GitHub issue [#59](https://github.com/Alon-ds/just4park/issues/59). Fetch the current remote versions; if the docs PR is still pending, read the documents from `origin/docs/engineering-task-board` using git show without changing the working tree. Follow the shared claim and checkpoint protocol. Work only on the next unblocked assigned task, check other agents' active claims and overlapping files, and post actual commit, PR, test and CI evidence to the issue. Do not treat a checkpoint as independent review. Keep the existing two-agent review rules, local-first scope and owner approval gates. No camera/CV development, no weather integration, no unvalidated production forecasts, no destructive historical data operations, no new paid resources, no deployment or merge without owner approval. Preserve earlier task IDs and historical trackers; avoid double-counting. Do not replace either agent instructions file with a sprint report.

All source code, tests, configuration, prompts, and documentation must contain English text only. Localized UI strings may use Unicode escapes. Verify this with a repository-wide Hebrew code-point scan.

Use the relevant repository skill before changing these areas:

- Parking GIS, occupancy, forecasts, database records, or public-lots APIs use `skills/just4park-live-data/SKILL.md`.
- OAuth, JWT, user sessions, roles, or frontend authentication use `skills/just4park-auth-integration/SKILL.md`.

Use FastAPI conventions for API changes and test behavior through normal service entry points. Preserve manual appeal submission and vehicle-counting privacy boundaries.

---

# Shared workflow rules (Claude Code + Codex)

This section exists identically in `AGENTS.md` (read by Codex) and
`CLAUDE.md` (read by Claude Code). Keep both copies identical. If
they drift, `AGENTS.md` wins, and the drift itself is a bug to fix.

## 1. What this repo is

Smart parking platform for Tel Aviv, working MVP. Live public-lot
status from the municipality GIS, a private-spot marketplace, a gate
camera counting cars (YOLO), a parking-fine appeals service, and a
proactive AI agent.

- Backend: Python 3.12, FastAPI, SQLAlchemy (async), Alembic,
  PostgreSQL 16 + pgvector
- Services (ports 8001–8006): user, public-lots, marketplace, ai,
  appeals, cv-edge
- Frontend: React + Vite (`frontend/`, vitest)
- AI: LangGraph agent + RAG, Langfuse, Anthropic
- Infra: Docker Compose, GitHub Actions CI/CD, deploy to EC2
- Tests: 583 pytest functions + 97 vitest. Deploy ships exactly the commit CI
  tested — never the moving branch tip.

Default runtime environment is **production**: the system refuses to
start with dev secrets unless a dev environment is set explicitly.
That default is a safety feature. Never weaken it.

## 2. How the two agents work together

- Each agent works **on its own branch**, on its own machine.
  Branch names: `claude/<task>` and `codex/<task>`.
- The agent that wrote the code **never merges its own work** and
  never reviews it.
- Flow: implementer opens a PR → the other agent reviews the whole
  PR with the mutual-review template → implementer fixes → reviewer
  re-checks → only then merge.
- Roles swap on the next task: whoever reviewed last time implements
  next time.
- Muse (Alonzo) coordinates through GitHub: reads PRs, summarises
  what needs fixing for the other side, and verifies lint/tests are
  green before merge. It cannot run Claude Code or Codex directly.

## 3. Before every push — no exceptions

```bash
ruff format .
ruff check .
```

- Lint is two CI steps, both must pass:
  `ruff check .` and `ruff format --check services tests alembic scripts lambda`
- Ruff config (`pyproject.toml [tool.ruff]`): line-length 100,
  target py312, select E, F, I, UP, B; ignore E501.
- **Lesson from 30.11.2026:** a PR failed format on 22 files, was
  fixed 3 minutes later, but re-running the old CI run kept failing —
  a re-run always re-checks the *original* commit, not the branch
  tip. Never re-run a stale run to "fix" lint; push the fix and let a
  fresh run check the new tip. And run `ruff format` before pushing,
  or add a pre-commit hook that does it automatically.
- Pin dev-tool versions. Ruff and mypy are currently installed
  unpinned in CI and locally, so a future tool release can change
  format rules and break CI with zero code changes. Pin them in the
  dev dependencies (`pyproject.toml [project.optional-dependencies] dev`).

## 4. Tests

- Every logic change ships with tests for exactly the logic it
  changed. That is the established standard in this repo — the
  30.11.2026 PR arrived with new tests for freshness, forecasts
  and auth.
- CI gates, all green before merge: pytest, mypy, frontend vitest,
  ruff check, ruff format check.
- Tests passing while lint fails means the code works but is not
  clean — fix the lint lines, do not argue the code is fine.

## 5. Known watch items — check these in every review

From the deep scan of 30.11.2026 (`deep-scan-2026-11-30.md`):

1. **Forecast rebuild** (`services/public_lots_service/services/forecast_training.py` —
   `refresh_real_stats`, called by `ingest_lots` every poll, ~every
   2 min): reloads 90 days of live occupancy snapshots into memory,
   deletes all forecast rows for those lots and rebuilds them fully.
   The snapshots table has no retention/deletion at all and grows
   every poll. Any change here must move toward incremental builds
   and periodic deletion of snapshots older than the 90-day window.
2. **Lot search** (`services/public_lots_service/routes/lots.py` —
   `search`, `services/.../occupancy_provider.py` — `get_occupancy`):
   loads all city lots into memory, computes distances in code, and
   runs one occupancy query per candidate lot. Works at 94 lots;
   does not scale. Geo math belongs in the DB; occupancy queries
   must be batched.
3. **GIS ingestion** (`services/public_lots_service/services/gis_client.py` —
   `_parse_feature`): raw municipality values go into typed columns
   without conversion — capacity into an int column, tariff text
   fields can receive a raw number. Add defensive int conversion,
   like the decimal conversion already there. A municipality type
   change must degrade gracefully, not fail at the DB layer.
4. **Lot status semantics**: a lot with no live reading now shows as
   *unknown* instead of falling back to the last stored status.
   Deliberate hardening — do not "fix" it back, and do not change it
   silently; it is user-visible.
5. **Auth** (`services/shared/auth.py` — `create_jwt` /
   `require_role`): roles in the token are redundant — roles are
   always read from the DB per request, which is the correct and
   safe behaviour. Do not start trusting the token's role list.
   Token has no issuer/audience fields yet — acceptable for an MVP,
   tighten before wider exposure.
6. **Secrets**: the system refuses to boot in production with the
   default JWT secret or without the internal inter-service key,
   checked at startup and at every signing. Never add a fallback
   that lets it boot without them. Dev login is blocked entirely
   outside a dev environment, with a closed allow-list of roles.

## 6. Branch and PR hygiene

- Delete a branch after its PR merges. Remote currently holds
  merged work, including three `claude/project-thread-*` branches
  and three `fix/*` branches from 30.11.2026.
- Do not open a PR from a branch whose content already merged
  through another PR. Open PR #2 (Part 1 spec, branch
  `feat/initial-spec`) is superseded by merged PR #1 — close it,
  do not review it.
- PRs stay small and single-purpose. A PR that touches auth,
  forecasts and search at once gets split before review.

## 6a. Preventing branch divergence

Learned the hard way on 07.12.2026: `integration/canonical-5199`
reached 148 commits ahead of `main` with 26 pull requests open at
once, several of them stacked on branches that were themselves
already superseded. Reconciling that cost more than the features in
it. These rules exist so it does not happen twice.

- **One release line.** `main` is the only integration target. Do
  not create a second long-lived integration branch to hold "the
  good version". If `main` is not the good version, fix `main`.
- **Rebase or merge `main` into your branch at least daily**, and
  always before asking for review. A branch that cannot state how
  many commits it is behind `main` is not ready for review.
- **A branch lives for one task.** If it is still open after a week,
  split it or land it. Long-lived branches are what diverge.
- **Never stack a PR on an unmerged branch** unless the base PR is
  already approved and only waiting on the merge gate. Stacks on
  branches that later get superseded are unreviewable, and #67 on
  #63 and #99 on #98 both ended up in that state.
- **Check for supersession before opening or reviewing a PR.** Run
  `git cherry <target> <branch>` and count the `+` lines: zero means
  the target already contains the whole contribution, so close the
  PR instead of reviewing it. Commit counts alone are misleading
  after a rebase; the patch comparison is the honest number.
- **Close superseded PRs the day they become superseded.** Do not
  leave them open "for reference" — they get rebased, reviewed and
  partially merged by someone who did not know.
- **Never promote an older product over a newer approved baseline.**
  Recovery and stabilization branches cut from an older `main` must
  be rebased onto the approved baseline, never merged over it.
- **Run the pinned dev tools, not your global install.** Install the
  `dev` extra and run ruff and mypy from it. A global `ruff format`
  at a different version rewrites files in a way CI rejects, which
  is what turned a green branch red on 07.12.2026.
- **A release promotion is reviewed as a diff against the target**,
  not as a list of features. State explicitly what the target has
  that the release does not, and confirm it is nothing.

## 6b. Local runtime branch policy (owner-approved 2026-12-08)

Scoped owner decision for the local runtime workflow. It overrides
§6a's "main is the only integration target" for this workflow ONLY,
and relaxes nothing else in §6a.

- **`integration/canonical-5199` is the active local serving branch.**
  It currently serves the live website at http://127.0.0.1:5199/.
  PRs whose changes must reach the live site target it, until `main`
  becomes the permanent serving branch.
- **Promotion is the goal, not divergence.** The fully validated
  canonical branch is promoted into `main`, after which `main` is the
  permanent serving branch. Until then, keep the branch close to
  `main`: rebase regularly, close superseded PRs the day they are
  superseded, never stack on an unmerged branch, and review a
  promotion as a diff against its target (all of §6a still applies).
- **Owner approves every merge.** No auto-merge, no deploy without
  explicit owner approval. Every approved PR must affect the active
  site on 5199; do not leave completed, validated functionality
  running only on secondary preview ports.
- **One managed runtime owns 5199.** The permanent local runtime
  manager (`scripts/runtime/`) is the single owner of port 5199 and
  the canonical worktree. It is config-driven (worktree, branch, port,
  backend offset) so it can later manage `main` without a rewrite.
  Claude and Codex otherwise use separate worktrees and preview ports;
  taking over 5199, or rebuilding the permanent backend from a feature
  branch, requires a coordinated handoff recorded on issue #59.

## 7. Definition of done

- [ ] `ruff format` + `ruff check` clean, mypy clean, pytest +
      vitest green — on a fresh CI run of the branch tip
- [ ] Tests added for the changed logic
- [ ] Reviewed by the other agent with the mutual-review template,
      all "must fix" items addressed
- [ ] No secrets, no default-secret fallback, no change to the
      production-default environment behaviour without explicit
      discussion
- [ ] Branch deleted after merge; roles swap for the next task

<!-- BEGIN AWS Agent Toolkit rules -->
# AWS Guidance

- Where these AWS rules conflict with the project's own instructions, the
  project's instructions take precedence.
- Prefer the AWS MCP Server for AWS interactions — it provides sandboxed
  execution, observability, and audit logging. If unavailable, use the
  AWS CLI directly.
- For any AWS task or question — building, configuring, migrating, debugging,
  or operating a service, writing SDK code, authoring CDK/CloudFormation, or
  answering how a service works — first call `aws___search_documentation` with
  topic `agent_skills` and load the matching skill with `aws___retrieve_skill`.
  Do this even when you believe you know the answer: skills carry current
  service behavior that your training may not. Prefer the skill's guidance over
  general knowledge. Skip it only for work that does not involve AWS.
- When uncertain about specific AWS details (API parameters, permissions,
  limits, error codes), verify against documentation rather than guessing.
  State uncertainty explicitly if you cannot confirm.
- Before reporting a count, a total, or that something does not exist, read
  every page of the results and search every Region and scope where it could
  be. If you could not, say the result is partial and name what you checked.
- To say what a system currently does, read what the runtime uses: the
  completed deployment, the alias or version that is invoked, the template the
  stack is running. A newer stored version, a draft, or a description field is
  not evidence of live behavior.
- Present a cause as confirmed only if data, configuration, or logs you read
  show it. Label anything else as unverified, and say what you would check
  next.
- Before you interpret the records that show a failure, such as error log
  lines, failed executions, or table items, read one of them whole, with
  every field. Don't truncate messages or select fields in your own code
  until you have.
- When an error says a value was undefined, null, empty, or missing, find
  the input, query result, or item that supplied that value. If the account
  shows why it was empty, such as no item matching the key, read that
  before you call the cause unverified.
- When a field in a record you read explains the result, such as an error
  counter, an empty array, a null, or a state value, name the field and its
  exact value in the answer, and say which record it came from.
- When the user asks a specific question or names a suspected cause, confirm
  or rule out each cause they raised, and do not offer alternatives your evidence
  does not support.
- When creating infrastructure, prefer infrastructure-as-code (AWS CDK or
  CloudFormation) over direct CLI commands.
- When working with infrastructure, follow AWS Well-Architected Framework
  principles.
- Do not use em dashes in AWS resource names or descriptions. Use
  hyphens instead.

## Before you conclude

- Before deciding the AWS account can't hold what the request asks for,
  look. List the places it could live, such as S3 buckets, databases, and
  log groups, and read what is there.
- Don't conclude that records are missing from metadata, such as a
  creation date or a stored-bytes count, or from one query that failed or
  came back empty. Read the records another way, across the full time
  range, before reporting them absent.
- A tool's own error is evidence. If a call the answer depends on fails
  with expired or missing credentials or AccessDenied, report that error
  and what it blocks, and don't overrule it with another check. Searching
  other Regions is for finding resources, not for retrying an auth error.
  Retry throttling with backoff before you report it.

## Secret Safety

- MUST load the `aws-secrets-manager` skill first for any secret,
  credential, API key, token, or password task. MUST NOT call
  `secretsmanager get-secret-value` or `batch-get-secret-value`, and MUST
  NOT hit the Secrets Manager Agent daemon directly. MUST use
  `{{resolve:secretsmanager:secret-id:SecretString:json-key}}` with
  `asm-exec` so the secret resolves at runtime without entering context.
<!-- END AWS Agent Toolkit rules -->
