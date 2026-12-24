# System Inventory

Audit date: 2026-12-02. Base: `main` @ `086a0b8` (CI push run green). Branch: `audit/production-readiness-2026-12`.
Legend: **VERIFIED** = observed by running it in this audit; **READ** = code read only; **NOT VERIFIED** = no evidence gathered.

## Services (FastAPI, Python 3.12)

| Service | Port | Status | Evidence |
|---|---|---|---|
| user-service | 8001 | implemented (Google OAuth, JWT, routines, dev-login in dev only) | OpenAPI route dump; tests pass |
| public-lots-service | 8002 | implemented (GIS ingest, search, gate counter, navigation ETA) | tests pass; GIS live call NOT VERIFIED |
| marketplace-service | 8003 | **partial**: listings/quotes/bookings real, payment is `PAYMENT_PROVIDER = "mock"` | `marketplace_service/services/bookings.py:25` |
| ai-service | 8004 | implemented (LangGraph agent, RAG, Langfuse); LLM calls mocked in tests | READ + tests |
| appeals-service | 8005 | implemented; Bedrock/Anthropic extraction mocked in CI, live checks skipped | 10 skipped tests |
| cv-edge-service | 8006 | implemented as demo; **no systemd unit in `deploy/systemd/`** (not deployed to EC2) | `ls deploy/systemd` |
| prediction_service | n/a | research/offline library, not a running service; migration adds isolated schema | `services/prediction_service`, `docs/audits/prediction-engine-audit-2026-12-02.md` |
| gis-poller | n/a | `scripts/poll_gis.py` (compose) and `lambda/gis_poller` | READ |

## Data stores
PostgreSQL 16 + pgvector (`pgvector/pgvector:pg16` in compose/CI). 11 Alembic revisions, single head `b8d7e4f90123`. Appeal files are Fernet-encrypted on the local filesystem; CV videos in a docker volume / `data/cv_videos`.

## Frontend
React + Vite in `frontend/`. `npm ci` + `npm run build` succeed (VERIFIED), vitest 18 files / 96 tests pass (VERIFIED). Token kept in `localStorage` (`auth/AuthProvider.tsx`, `api/client.ts`).

## External integrations
| Integration | Where | Status |
|---|---|---|
| Tel Aviv municipal GIS layer 970 | `public_lots_service/services/gis_client.py` | implemented; live call NOT VERIFIED (external scanning forbidden/out of scope) |
| Anthropic API (chat) | `ai_service/agent/graph.py` | implemented; mocked in tests |
| AWS Bedrock (appeals extraction), Amazon Location (ETA) | appeals / navigation | implemented; live NOT VERIFIED |
| Voyage embeddings | `ai_service/rag/embedder.py` | optional |
| Langfuse | `ai_service/agent/graph.py` | optional, failure-tolerant (try/except) |
| HebCal | `prediction_service/sources.py`, `collector.py` only (offline research) | partial; not in request path |
| Google Maps | **no references found** in services/frontend; Google is used only for OAuth | not applicable |
| Google OAuth | `user_service/services/oauth.py` | implemented, live NOT VERIFIED |

## Deployment & CI/CD
- Compose (`docker-compose.yml`): all services, `ENV: dev`, postgres exposed on 5433, default `postgres/postgres` credentials (local only).
- Production path: systemd units bound to `127.0.0.1`, nginx reverse proxy, one uvicorn worker each, deploy over SSH to EC2 (`deploy/`, `scripts/deploy.sh`).
- Workflows: `ci.yml` (ruff, pytest with pgvector, migration drift check, mypy, frontend lint+test), `cd.yml` (opt-in via `vars.EC2_DEPLOY_ENABLED`, re-verifies CI for exact SHA), `integration-verification.yml`.
- Latest `main` CI: success (`gh api actions/runs`, 2026-12-02); CD runs `skipped` (deploy not enabled).

## Open PRs / issues at audit time
Open PRs #53-#64 (pricing, search v2, ranking v2, tariff registry, prediction research, UI design system, docs). Open issues: #59 (MVP backlog), #47 (weather context). Not reviewed line-by-line; this audit covers `main` only.
