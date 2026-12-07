# Security Audit

Methods run: `bandit -r services/` (VERIFIED), `pip-audit` (VERIFIED), `npm audit` (VERIFIED), OpenAPI route/auth enumeration of all 6 apps (VERIFIED), targeted code reading. **Semgrep: NOT RUN** (not installed in this environment). No traffic was sent to external hosts. No penetration/load/chaos tests were executed (see "Not verified").

## Tool results
- **bandit**: 0 high, 0 medium, 9 low. All low: B101 assert (3), B105 false positives on constant names/URLs (6; includes the dev-only default secret string, guarded below).
- **pip-audit**: 3 findings in 2 packages. `python-jose 3.5.0` PYSEC-2026-4298 (HMAC init accepting asymmetric key material; only exploitable when `algorithms` is not restricted - `verify_jwt` pins `algorithms=["HS256"]` and uses a symmetric secret, so **not exploitable as configured**). `ecdsa 0.19.2` PYSEC-2026-1325 (Minerva timing, no fix; no ECDSA signing used). Both: P2, track upstream / consider migrating to PyJWT.
- **npm audit** (frontend): 18 total. Production-reachable (`--omit=dev`): 4 high - `axios` (several advisories, direct dep), `react-router-dom`/`react-router`/`@remix-run/router` (open redirect/XSS, direct dep). Dev-only: 2 critical (vitest/tinypool), vite high. Fixes available through semver-major `npm audit fix --force`; not applied here.

## OWASP Top 10 checklist
| # | Item | Result |
|---|---|---|
| A01 Access control | All business routes require auth (route dump). The only unauthenticated routes: `/health`, OAuth start/callback, `/appeals/meta`, `/auth/dev-login` (404 outside dev, tested), and `lots/ingest` + `lots/{id}/events` (X-Internal-Key, constant-time compare). Quotes/bookings/listings check ownership (403); gate config requires an explicitly assigned `gate_operator_id` (`gate_counter.require_gate_operator`), not just the host role. AI conversation threads are keyed `user_id:conversation_id`. No IDOR found in reading; automated cross-user tests exist for routines, bookings. |
| A02 Crypto | JWT HS256. Secret guard rejects empty/default; **length not enforced before this audit (fixed, SEC-01)**. Appeal files Fernet-encrypted; key required outside dev. |
| A03 Injection | SQLAlchemy ORM/bindparams throughout; no f-string SQL found in services. |
| A04 Insecure design | Self-service `become-host` grants host role with no vetting; mitigated because gate/lot operations need explicit operator assignment. Payments mocked. |
| A05 Misconfiguration | CORS: empty allow-list outside dev (same-origin via nginx). Prod default `ENV=prod`. Containers run as root, no `HEALTHCHECK`, no `.dockerignore` (SEC-05). |
| A06 Vulnerable components | See tool results. |
| A07 Auth failures | JWT 24h, no refresh/revocation, no `iss`/`aud` (SEC-03, acknowledged in CLAUDE.md). Roles re-read from DB per request (good). OAuth state in secure cookie + constant-time compare (READ). |
| A08 Integrity | CD deploys the exact CI-verified SHA and re-checks CI via API. Actions pinned to major tags, not SHAs (P3). |
| A09 Logging | Request log has method/path/status only; no bodies or tokens. No security-event/audit logging. |
| A10 SSRF | Outbound URLs come from settings, not user input. Not exhaustively traced. |

## Findings
| ID | Sev | Finding | Status |
|---|---|---|---|
| SEC-01 | P1 | Production guard accepted any non-default `JWT_SECRET`, including 1-character secrets, enabling offline brute force/forgery of any user's token (roles are DB-read, but `sub` forgery = full account takeover). | **FIXED on `main`** (found on audited base `086a0b8`; an equivalent guard, `check_jwt_secret`, requires >=32 bytes and rejects default/whitespace/`change-me`, landed via PR #96 while this audit was open). This audit's own duplicate patch was dropped at merge. Deploy impact: `deploy/env.example` already instructs `openssl rand -hex 32`; verify the real staging/prod secret is >=32 bytes. |
| SEC-02 | P1 | Frontend prod dependencies with known high advisories (axios, react-router-dom). | OPEN (needs semver-major bump + regression run; left for implementer/reviewer per repo policy) |
| SEC-03 | P2 | No `iss`/`aud`, no revocation; 24h bearer in `localStorage` (XSS = token theft). | OPEN |
| SEC-04 | P2 | Rate limiter is per-process, in-memory, bypassed when `ENV in (test, dev)`, bucket dict never evicts idle IPs (slow memory growth), no per-user or login-specific limits. Client IP relies on uvicorn trusting `127.0.0.1` proxy headers - **NOT VERIFIED at runtime**. | OPEN |
| SEC-05 | P2 | Dockerfiles run as root, no healthcheck, `pip install .` unpinned transitive deps (uv.lock exists but is not used by image builds). | OPEN |
| SEC-06 | P2 | python-jose/ecdsa advisories (not exploitable as configured). | OPEN |
| SEC-07 | P3 | Compose publishes Postgres on 5433 with `postgres/postgres`. Local-only by design; must never be used as a cloud config. | accepted |
| SEC-08 | P3 | `assert` in runtime paths (B101). | OPEN |
