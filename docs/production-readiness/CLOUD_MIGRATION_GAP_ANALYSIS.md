# Cloud Migration Gap Analysis

Nothing was deployed and no cloud resources were created. Findings come from reading config and code.

| ID | Gap | Evidence | Sev |
|---|---|---|---|
| CLD-01 | Service URL defaults point at `localhost` (`USER_SERVICE_URL`, `PUBLIC_LOTS_SERVICE_URL`, `MARKETPLACE_SERVICE_URL`, `APPEALS_SERVICE_URL`, `GOOGLE_REDIRECT_URI`, `APPEALS_DEMO_FORM_URL`) in `shared/config.py`. They are overridable by env, and `deploy/env.example` lists them, but a missing variable silently falls back to localhost instead of failing. | config.py | P2 |
| CLD-02 | nginx and systemd hard-code `127.0.0.1:800x` (single-host topology). Container platforms (ECS/EKS) need service discovery and an ALB instead. | `nginx/*`, `deploy/systemd/*` | P2 |
| CLD-03 | In-memory state (rate-limit buckets, agent conversations, CV run manager) fails with multiple replicas. | middleware.py, graph.py, cv_edge_service/runs.py | P1 for scaling beyond 1 replica; P2 for single instance |
| CLD-04 | Local filesystem: appeal ticket files and CV videos live on local disk/volume. Multi-instance or container restart needs S3/EFS (with the Fernet key kept). | `appeals_service/services/storage.py`, `cv_edge_service/storage.py` | P1 for multi-instance |
| CLD-05 | Scheduled jobs are systemd timers (prune, appeals purge) and a compose poller; the Lambda GIS poller exists. Multiple replicas of `scripts/poll_gis.py` would duplicate ingestion (ingest endpoint idempotency not verified). | `deploy/systemd`, `lambda/gis_poller` | P2 |
| CLD-06 | Architecture: images build from `python:3.12-slim` (multi-arch) and CPU torch from the PyTorch CPU index. AMD64 vs ARM64 builds were **NOT VERIFIED** (no docker build performed). | Dockerfile* | P3 |
| CLD-07 | Secrets: loaded from `/etc/just4park/env`. No Secrets Manager/SSM integration. `docker-compose.yml` reads `.env`. No secret found committed (see below). | deploy/env.example | P2 |
| CLD-08 | Compose DB password `postgres`, port exposed. For cloud use a managed DB with TLS; connection string has no TLS parameter handling documented. | docker-compose.yml | P2 |
| CLD-09 | Dockerfile CMD defaults to user-service only; no per-service image tags, no healthcheck, root user. | Dockerfile | P2 |
| CLD-10 | CORS allow-list is empty outside dev: a split-origin frontend (CDN) will break until configured. | middleware.py | P2 |
| CLD-11 | Rate limiting trusts proxy headers from loopback only; behind ALB/CloudFront the client IP handling must be re-verified (**NOT VERIFIED**). | middleware.py | P2 |
| CLD-12 | Production secret scan: `grep` for key-like tokens in tracked source found no credentials (only placeholders and the documented dev default). Full-history scan **NOT VERIFIED** (no gitleaks). | - | - |
