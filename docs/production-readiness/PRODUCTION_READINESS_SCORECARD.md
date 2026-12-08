# Production Readiness Scorecard

Each category is scored 0-100 by the auditor from the evidence cited; scores are judgement, not measurement. Categories with no executed test are capped and marked.

| Category | Weight | Score | Weighted | Basis |
|---|---|---|---|---|
| Security | 20% | 68 | 13.60 | Strong authz/idempotency design, no P0; weak-secret P1 fixed on main (PR #96); prod frontend advisories open, token model basic |
| Functional completeness | 15% | 65 | 9.75 | 560 backend + 96 frontend tests pass; payments mocked; CV not deployed; live external integrations NOT VERIFIED |
| Cloud readiness | 15% | 45 | 6.75 | Single-host assumptions, in-memory state, local files, root containers |
| Database | 10% | 82 | 8.20 | Exclusion constraint, Numeric money, timestamptz, clean migration round trip; no erasure path, perf NOT VERIFIED |
| Reliability | 10% | 55 | 5.50 | Good error mapping and fallbacks; single instance, no chaos tests |
| Performance | 10% | 40 | 4.00 | No load test run; search/ingest improvements read in code only |
| AI agent | 5% | 78 | 3.90 | Bounded loops, token isolation, no autonomous booking; no token budget; live injection untested |
| CI/CD | 5% | 75 | 3.75 | Pinned tools, migration drift check, SHA-verified opt-in CD; actions not SHA-pinned |
| Observability | 5% | 40 | 2.00 | Request logs + health; no metrics, alerts, audit log in repo |
| Privacy | 3% | 70 | 2.10 | Encrypted appeal files, purge timer, manual submission preserved; no erasure flow |
| Cost | 2% | 50 | 1.00 | No LLM budget controls; not otherwise assessed |
| **Total** | 100% | | **60.55 -> 61 / 100** | |

Arithmetic: 13.60+9.75+6.75+8.20+5.50+4.00+3.90+3.75+2.00+2.10+1.00 = 60.55.
