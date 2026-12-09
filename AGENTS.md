# Development instructions

## Active workspace and branch

- The only active branches are `devloper` for all development and testing, and `main-1` for stable releases. `main1` (without a hyphen), `main` and all other branches are historical; preserve them, but never use them for development, merge/sync/push from them, or deploy from them. GitHub's default-branch setting is separate and must point to `main-1` once an administrator configures it. The live hosting branch must also be verified in AWS; do not deploy or modify hosting settings without separate owner approval.
- All release PRs use base `main-1` and head `devloper`. Preserve both branches, require exact-head CI and owner approval before promotion; never force-push. If the two branches diverge, reconcile on `devloper` and test the resulting commit before promotion.

- Owner's only active local checkout: `/Users/alon/just4park` (`~/just4park`).
- Active development branch: `devloper`. Before changing files, verify the repository root, current branch and working-tree status. Do not create additional branches or worktrees.
- Claude, Codex and other agents must use this checkout for all owner-local development, testing, Docker, AWS, frontend and backend work. On other machines or remote CI, use the actual checkout root; never hardcode the owner's absolute path into application code.
- `just4park-canonical-5199` and `integration/canonical-5199` are historical only. Do not start, edit, merge, delete or use them as runtime targets. Historical documents may retain their original references. Any obsolete canonical containers may be stopped only after their dependencies are recorded; preserve their images, data volumes, credentials and a documented restart path.
- Coordinate shared work in issue #59. Do not overwrite another agent's changes, force-push, merge to `main-1` or deploy without the owner's approval.

## Runtime

- The only active local website is `http://127.0.0.1:5199/`, served by the frontend in the root Compose project from this `devloper` checkout.
- Use Compose from the active root; verify Compose project, container labels, source revision and ports before restarting anything. The controlled `devloper` project includes frontend, PostgreSQL, all backend services, RAG indexing and GIS polling. Backend ports are 8001–8006; PostgreSQL host port is 5433.
- Do not silently redirect to an old runtime. Do not delete persistent volumes, remove branches or stop unrelated stacks. Preserve obsolete runtime containers and volumes for rollback; disconnect their services only after recording dependencies and restart instructions.
- Keep local configuration and secrets out of Git. Validate AWS host authentication and container authentication separately; never reuse old workspace-specific mounts or assume a profile is valid based on its name.
- Keep paid AWS calls and gated features opt-in; verify host and container AWS authentication separately and verify actual end-to-end results before claiming a feature works.
- Run relevant tests before pushing to devloper. Report blockers and actual test evidence. The owner approves promotion to `main-1`.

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
