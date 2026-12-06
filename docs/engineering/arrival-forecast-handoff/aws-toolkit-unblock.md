# AWS toolkit prerequisites and local execution recovery

Checkpoint: 2026-12-06. Reviewed Codex #82 head 4bbc9aabad782604b15665cc78770bd0a7c12bde. AGENTS.md and CLAUDE.md contain identical AWS Agent Toolkit and Secret Safety rules. The checkpoint reports unavailable aws___search_documentation and aws___retrieve_skill and missing aws-secrets-manager skill in local roots. The two repository paths skills/aws-secrets-manager/SKILL.md and .claude/skills/aws-secrets-manager/SKILL.md returned 404 at the reviewed SHA. This is not proof that no installation exists on the owner's machine. Do not invent a substitute skill or remove safeguards.

## Owner installation (official AWS instructions)
Codex terminal: codex plugin marketplace add aws/agent-toolkit-for-aws
Open Codex, run /plugins and install aws-core. Start a fresh session.
Claude Code: /plugin install aws-core@claude-plugins-official then /reload-plugins.
Alternative: AWS CLI 2.35.0+ supports aws configure agent-toolkit. Review installer changes; preserve repository rules and do not overwrite unrelated MCP configuration. Choose one installation method per client; avoid duplicate servers. Installation is owner-side, not an AWS resource deployment.

Official sources:
- https://docs.aws.amazon.com/agent-toolkit/latest/userguide/quick-start.html
- https://docs.aws.amazon.com/agent-toolkit/latest/userguide/getting-started-aws-mcp-server.html
- https://docs.aws.amazon.com/secretsmanager/latest/userguide/retrieving-secrets-ai-agents.html
- https://github.com/aws/agent-toolkit-for-aws/tree/main/plugins/aws-core

Verify actual tool availability in a fresh session using /mcp and a documentation-only skill search. Load the official aws-secrets-manager skill before credentials or IAM work. The plugin can connect for documentation without AWS credentials. Do not retrieve plaintext secrets. If skill or docs MCP remains unavailable, mark AWS-specific tasks BLOCKED, report exact error; no fake local skill or bypass. Once required guidance is loaded and owner approves, verify the intended AWS profile and actual backend credential chain, IAM and region without disclosing secrets. Live Location requests require separate authorized bounded spend. Do not alter IAM automatically.

## Continue all unblocked local work
Read the AWS Location end-to-end handoff. Preserve active worktrees and use separate disposable local test DB. Work that does not involve AWS account operations can proceed: frontend-to-local-backend proxy, auth integration using existing dev-only mechanisms, input confirmation, UI error states, stale-request protection, deterministic existing mock route flows, candidate ETA and forecast display, null/demo/shadow semantics, pricing and ranking contract, review and tests. Use existing mocks without initializing AWS clients. AWS-specific SDK modifications and checks requiring missing guidance remain blocked under repository rules.

If browser automation host is unavailable, use local terminal HTTP checks to known loopback ports, existing offline tests and testable API contracts; report browser acceptance blocked rather than claiming a full end-to-end result. Do not expose auth tokens or private coordinates in logs. Check actual service health and runtime settings, not just checked-in defaults. Do not claim routing disabled is the confirmed runtime root cause.

Latest reports: Claude 142 Playwright passes (71 Chromium + 71 WebKit) at 6387ad9e, includes six formerly skipped backend journeys; not proof of real AWS routing. Codex #82 reports 790 passed, 8 skipped, 2 live Bedrock deselected at 4bbc9aab after integrating CTO prediction patches. Frontend forecast-card acceptance remains outstanding. These are reported results, not independent reruns. Prioritize exact-head mutual review, contract reconciliation and deterministic 120-minute arrival display. Keep validated-real forecast release gate unchanged.

Report each acceptance boundary separately: toolkit installed, official skill loaded, documentation tool available, local mock integration, actual AWS readiness, authorized live route, physical GPS, forecast display, production model validation. Update Issue #59 with exact SHA and evidence. No merge, deployment, broad IAM grants, paid calls without approval, destructive operations or fabricated results.
