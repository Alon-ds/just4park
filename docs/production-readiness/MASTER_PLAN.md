# Master Plan

Statuses: NOT_STARTED / IN_PROGRESS / FAILED / BLOCKED / FIXED / VERIFIED / NOT_APPLICABLE. Owner `audit` = this audit agent; per repo rules the implementer of a fix never reviews it, so every FIXED item needs review by the other agent before merge.

| ID | Task | Pri | Sev | Acceptance criteria | Status | Evidence |
|---|---|---|---|---|---|---|
| T-00 | System discovery & inventory | 1 | - | All services/integrations mapped | VERIFIED | SYSTEM_INVENTORY.md |
| T-01 | Lint/format/types | 1 | - | ruff check+format, mypy clean | VERIFIED | ruff 0.8.6 "All checks passed"; mypy "no issues in 105 files" |
| T-02 | Backend tests | 1 | - | pytest green on real pgvector DB | VERIFIED | 556 passed/10 skipped before changes; 560/10 after |
| T-03 | Frontend build+tests | 1 | - | `npm run build`, vitest | VERIFIED | build OK; 18 files/96 tests pass |
| T-04 | Static security scan | 1 | - | bandit, pip-audit, npm audit run | VERIFIED | SECURITY_AUDIT.md. Semgrep NOT RUN |
| T-05 | Auth/IDOR review | 1 | P1 | Every route classified | VERIFIED | OpenAPI dump; no IDOR found |
| T-06 | JWT secret strength | 1 | P1 | Prod rejects <32-char secret | FIXED (on main, PR #96; audit patch superseded) | `tests/test_jwt_secret_guard.py`, `tests/test_production_guard.py` on main |
| T-07 | DB migration round trip | 1 | - | up/down/up and `alembic check` | VERIFIED | DATABASE_AUDIT.md |
| T-08 | AI agent review | 2 | - | Loops, authz, isolation | VERIFIED (code read); live prompt injection NOT VERIFIED | AI_MODEL_AUDIT.md |
| T-09 | Cloud gap analysis | 2 | - | Localhost/state/fs listed | VERIFIED (read) | CLOUD_MIGRATION_GAP_ANALYSIS.md |
| T-10 | Replace payment mock with PSP | 1 | P1 | Real charge/refund + webhook tests | NOT_STARTED | RISK-02 |
| T-11 | Bump axios / react-router-dom | 1 | P1 | `npm audit --omit=dev` shows 0 high; vitest+build green | NOT_STARTED | RISK-03 |
| T-12 | Externalise state (Redis rate limit, conversation store, S3 files) | 2 | P1/P2 | 2 replicas pass smoke test | NOT_STARTED | RISK-04 |
| T-13 | Containers: non-root, healthcheck, `.dockerignore`, lockfile install | 2 | P2 | Image builds, runs as non-root | NOT_STARTED | RISK-08 |
| T-14 | Load test (isolated local) | 2 | P2 | p95 latency for search, booking, assistant under N rps | NOT_STARTED | not run in this audit |
| T-15 | Chaos/failure injection (DB down, GIS down, LLM down) | 2 | P2 | Documented degradation | NOT_STARTED | health returns 503 when DB down: READ only |
| T-16 | JWT iss/aud, shorter TTL, revocation | 2 | P2 | Tokens validated for iss/aud | NOT_STARTED | RISK-06 |
| T-17 | LLM budget (`max_tokens`, per-user cap) | 3 | P2 | Cap enforced + test | NOT_STARTED | RISK-15 |
| T-18 | Audit logging + metrics/alerts | 3 | P2 | Security events logged | NOT_STARTED | RISK-12 |
| T-19 | Docker build amd64/arm64 | 3 | P3 | Both build | NOT_STARTED | not run |
| T-20 | Update stale CLAUDE.md/AGENTS.md watch items | 3 | P3 | Items 1-3 reflect code (keep both files identical) | NOT_STARTED | RISK-20 |
