# Risk Register

Severity: P0 critical (security/irreversible loss/unauthorized financial action), P1 high, P2 moderate, P3 low. **No P0 was found.** "Verified" means observed in a tool run or test in this audit.

| ID | Sev | Risk | Evidence | Remediation status |
|---|---|---|---|---|
| RISK-01 (SEC-01) | P1 | Production accepted short/weak `JWT_SECRET` | `config.py` guard only rejected empty/default; new tests failed before the fix (4 red), pass after | **FIXED on `main`** via PR #96 (`check_jwt_secret`, >=32 bytes). Audit's own patch (4 red tests -> green, suite 560 passed) was superseded and removed when resolving the merge conflict |
| RISK-02 (ARC-09) | P1 | Payments are mocked (`PAYMENT_PROVIDER="mock"`): bookings carry no real charge/refund | `marketplace_service/services/bookings.py:25` | OPEN: blocker for any production with real money; staging OK |
| RISK-03 (SEC-02) | P1 | Frontend prod deps with high advisories: axios, react-router-dom | `npm audit --omit=dev`: 4 high | OPEN: needs semver-major bumps + vitest run; deliberately not bundled with this audit PR |
| RISK-04 (CLD-03/04) | P1 (if >1 replica) | In-memory state and local-disk files break horizontal scaling | middleware.py, graph.py, storage.py | OPEN: keep single instance, or add Redis/S3 first |
| RISK-05 (SEC-04) | P2 | Rate limiting per-process, dev/test bypass, no eviction, proxy-IP handling unverified | middleware.py | OPEN |
| RISK-06 (SEC-03) | P2 | No `iss`/`aud`/revocation; token in localStorage | auth.py, frontend | OPEN (acknowledged in CLAUDE.md) |
| RISK-07 (SEC-06) | P2 | python-jose / ecdsa advisories (not exploitable as configured) | pip-audit | OPEN |
| RISK-08 (SEC-05/CLD-09) | P2 | Containers run as root, no healthcheck, no `.dockerignore` | Dockerfile* | OPEN |
| RISK-09 | P2 | One static `INTERNAL_API_KEY`, no rotation | lots.py:62 | OPEN |
| RISK-10 | P2 | Appeal Fernet key rotation not designed; files on one host | appeals storage | OPEN |
| RISK-11 (DB-05) | P2 | No user-erasure path; FKs without delete policy | models | OPEN |
| RISK-12 | P2 | No security/audit event logging, no metrics/alerting config in repo | middleware.py | OPEN |
| RISK-13 | P3 | No CV video disk quota | cv storage | OPEN |
| RISK-14 | P2 | `become-host` is self-service | user_service/routes/auth.py:77 | OPEN: product decision |
| RISK-15 (AI-03) | P2 | No `max_tokens`/per-user LLM budget | graph.py:100 | OPEN |
| RISK-16 (DB-01) | P2 | Float tariffs; must be Decimal-converted before billing | public_lot.py | OPEN |
| RISK-17 (DB-09/10) | P2 | Connection budget and pgvector extension privileges on managed DB | alembic | OPEN |
| RISK-18 | P2 | Performance/load and chaos behaviour **NOT VERIFIED** | not run | OPEN |
| RISK-19 | P3 | `assert` in runtime paths | bandit B101 | OPEN |
| RISK-20 | P3 | CLAUDE.md "known watch items" 1-3 are stale (already implemented) | forecast_training.py, lots.py, gis_client.py | OPEN: doc cleanup |
| RISK-21 | P3 | Repo rule "English only" (CLAUDE.md) is violated by raw Hebrew code points in 9 files: `docs/architecture/weather-integration-decision.md`, `docs/audits/prediction-engine-audit-2026-12-02.md`, `services/appeals_service/services/drafting.py`, `services/prediction_service/{features,pipeline,validation}.py`, `tests/appeals_service/{conftest,test_appeals_api}.py`, `tests/prediction_service/test_features_and_gates.py` (scan run in this audit) | OPEN: not changed here; some may be intentional locale fixtures, owners should convert to Unicode escapes |
