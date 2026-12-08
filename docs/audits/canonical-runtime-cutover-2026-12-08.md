# Canonical local runtime cutover

Date: 2026-12-08 (UTC)

## Previous runtime

- Port 5199 was Vite PID 27901 from `/Users/alon/Desktop/just4park-canonical-5199/frontend`, branch `claude/appeals-sprint4-integration`, SHA `b959f6fc25328058e0830e9d97ca2b1240057eee`.
- Its startup command was `node frontend/node_modules/.bin/vite --host 127.0.0.1 --port 5199 --strictPort`.
- Port 8004 was AI Service PID 90731 from the same worktree, started with `uvicorn services.ai_service.main:app --host 127.0.0.1 --port 8004`.
- The remaining recovered API containers served ports 8001-8003, 8005 and 8006. They were configured for the recovered PostgreSQL service and historical database `just4park` on host port 5433 (revision `a4c2e1d8f907`).
- Claude confirmed the worktree was clean and stopped only PIDs 27901 and 90731 with SIGINT. The worktree and its commits remain intact.

## Canonical runtime

- Canonical branch: `integration/canonical-5199`.
- Runtime source SHA: `aca4863c31249ec1d15c0690ae97dde0ac08bb45`.
- Frontend: PID 93448, cwd `/Users/alon/Desktop/just4park-canonical-integration-20261207/frontend`, listening at `http://127.0.0.1:5199`.
- Startup command: `J4P_BACKEND_PORT_OFFSET=10100 npm run dev -- --host 127.0.0.1 --port 5199 --strictPort`.
- The Vite proxy maps `/api/users`, `/api/lots`, `/api/marketplace`, `/api/assistant`, `/api/appeals`, and `/api/cv` exclusively to ports 18101-18106. The frontend has no proxy target on ports 8001-8006.
- Candidate services 18101-18107 connect to the isolated database `just4park_cp003_auth` on port 55439. PostgreSQL is 16.16 and provides `vector` and `btree_gist`; its current Alembic revision is `a8f1d3c6e902`.
- The historical database and its volume were not modified.

## Runtime provenance and verification

- Local Docker images were built by `scripts/build_local_images.sh` from this SHA for user, public-lots, marketplace, AI, appeals, CV edge, GIS poller, and RAG indexer.
- The active candidate service containers carry earlier revision labels (`1dfc1c13` for the user container and `bb52f26f` for the other six). A byte hash comparison of 120 Python files under `services/` plus `scripts/poll_gis.py` found zero mismatches against this canonical worktree in all seven containers.
- Direct health requests through the 5199 proxy returned HTTP 200 for all six services. Driver, host, and dual-role development login and `/auth/me` returned HTTP 200 through the same proxy.
- Real-browser, real-backend search against 5199 returned HTTP 200 from public Search V2 and private listing search; Hebrew RTL was present. Deterministic Playwright tests were run separately with API route mocks and are not counted as real-backend acceptance.

## Safe rollback

Keep the previous Claude worktree untouched. To restore the canonical preview if the 5199 Vite process exits, restart it from the canonical worktree using the startup command above. Port 5319 was also used as a canonical preview with the same isolated backend mapping. Do not reconnect the canonical frontend to recovered ports 8001-8006; those services use the historical database.

An older standalone GIS polling process (PID 1758) remains under the preserved Claude worktree. Read-only inspection shows it targets port 8002, has a 600-second interval, and its recent logs contain an invalid internal-key response. It was not stopped without a separate coordinated handoff, and a second poller was not started.

## Isolated migration evidence

- Empty database: `alembic upgrade head`, `alembic current`, and `alembic check` passed at `a8f1d3c6e902`.
- Representative `a4c2e1d8f907` schema: a clean disposable database was upgraded to `a4c2e1d8f907`; synthetic fixture rows were inserted; upgrade to head and `alembic check` passed. The clone retained 1 listing, 2 bookings and 2 availability windows, and both `bookings_no_overlap` and `bookings_driver_no_overlap` constraints were present.
- The separate isolated database stamped `f1e2d3c4b5a6` has no matching revision in the current Alembic graph and was left unchanged.
- The historical database at port 5433 was read only. It reports 2 listings, 2 bookings and 4 availability windows at `a4c2e1d8f907`.
