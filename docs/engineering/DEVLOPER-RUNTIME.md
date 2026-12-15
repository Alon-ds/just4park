# Controlled local runtime for `devloper`

Effective 2026-12-08, all local development and testing use branch `devloper` in the active checkout. The only local website is <http://127.0.0.1:5199/>. `main-1` is the release branch and the only PR base. Historical branches and old runtime data remain preserved.

## Start and inspect

From the repository root, check `git branch --show-current` and `git status --short --branch`. Confirm the branch is `devloper` and keep existing working-tree changes. Start the root Compose project through its branch guard:

```sh
scripts/dev_runtime.sh up
scripts/dev_runtime.sh ps
```

The project owns the frontend on loopback port 5199, APIs on loopback ports 8001–8006, and PostgreSQL on host port 5433. It also runs the GIS poller and one-time RAG indexer. Search and prediction are provided by the public-lots API; there is no separate prediction container. The PostgreSQL data uses the existing `just4park_pgdata` named volume. Uploaded CV videos use `just4park_cv_videos`; frontend dependencies use `just4park_frontend_node_modules`.

The frontend bind-mounts `frontend/` for hot reload and proxies to backend services by Compose DNS. Backend API ports remain published on loopback for host tools. The Compose project name is `just4park`; do not start this file under a second project name because that would create a separate database volume. The start script labels images with the current commit and a `-dirty` suffix when the checkout contains local changes.

Before restarting or replacing containers, inspect `docker compose ls --all`, `docker ps --no-trunc`, Compose project labels, image revision labels, mounts, and bound ports. Do not run `down -v`, remove volumes, or stop unrelated projects.

## Runtime checks

```sh
curl -fsS http://127.0.0.1:5199/
for port in 8001 8002 8003 8004 8005 8006; do curl -fsS "http://127.0.0.1:$port/health"; done
```

Use browser journeys and service/API calls against `5199` for user-facing acceptance. Check database health in each service response. Ticket extraction must use a synthetic fixture; never submit or retain a real ticket during testing. Prediction output must preserve its reported confidence, validation state, and abstention. Marketplace tests must avoid creating real bookings or contacting users.

## Optional paid integrations

Keep external providers disabled unless the task explicitly opts in and valid runtime credentials are available. Amazon Location routing is controlled by `SEARCH_V2_ROUTING_ENABLED`; Bedrock ticket extraction is controlled by `APPEALS_EXTRACTION_PROVIDER=bedrock`, with `BEDROCK_MODEL=us.anthropic.claude-sonnet-5-5` in `us-east-1`. A UI or health response does not prove AWS authentication. Verify host AWS authentication and container AWS authentication separately. Do not copy credentials into `.env`, Git, logs, or this document. Follow the current AWS credential procedure before forwarding credentials into containers. Billable live calls require an explicit opt-in and must be verified with an actual feature flow.

## Disconnecting the historical canonical runtime

The historical canonical services use isolated APIs on 18101–18106 and the separate `just4park-local-pg-v31` PostgreSQL runtime/database, plus a read-only mount of `/Users/alon/.aws/just4park-routing` on public-lots and a marketplace media mount from the historical checkout. Preserve these containers, images, database containers and volumes, credential files, media files and Git branches. The root checkout also has a second `just4park-recovered-postgres-1` container that owns host port 5433 and volume `just4park-recovered_pgdata`; legacy host-run APIs in this checkout were connected to that port. Stop those host APIs before switching databases. If port 5433 must be assigned to the root Compose database, stop the recovered PostgreSQL container after disconnecting its clients; retain its container and volume for rollback.

Before disconnecting services, copy the inventory in `docs/audits/canonical-runtime-cutover-2026-12-08.md` forward with current IDs and labels. After recording the inventory and confirming the `devloper` Compose services are healthy, stop only the historical application containers (user, public-lots, marketplace, AI, appeals, CV and GIS poller), and stop the recovered PostgreSQL container only if needed to free port 5433. Do not remove containers or volumes.

To roll back, stop the `devloper` Compose project with `scripts/dev_runtime.sh stop`, start the preserved recovered PostgreSQL container if it was stopped, then start the recorded historical application containers with `docker start <container names>`. To restore the former host-run APIs, launch their recorded Uvicorn commands from this checkout. Start the preserved canonical Vite frontend from its historical checkout with `J4P_BACKEND_PORT_OFFSET=10100 npm run dev -- --host 127.0.0.1 --port 5199 --strictPort`. Never connect that frontend to ports 8001–8006, which belong to `devloper`.

The dated cutover audit records the observed container names and dependencies. If names change, refresh that record before disconnecting anything. Rollback must not delete or recreate volumes.

## Branch and PR flow

Commit and test changes on `devloper`. CI runs on pushes to `devloper` and `main-1`, and on PRs targeting `main-1`. Once the exact `devloper` head passes CI and independent review, prepare a PR from `devloper` to `main-1` for owner approval. Never merge automatically, merge to `main`, force-push, or deploy automatically.
