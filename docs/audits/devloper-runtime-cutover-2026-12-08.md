# `devloper` runtime cutover record

Date: 2026-12-08 (Asia/Jerusalem)

## Pre-cutover inventory

- Active checkout: `/Users/alon/just4park`, branch `devloper`, commit `1a4faff` at inspection. Other local edits were present and left untouched.
- Website on port 5199 was a host Vite process from this checkout (`npm run dev --host 127.0.0.1 --port 5199 --strictPort`, PID 30768/30794 at initial inspection). Port 5200 was a separate Vite process and was not part of this cutover.
- Host Uvicorn processes from this checkout owned ports 8001–8005: user PID 76951, public-lots PID 87048, marketplace PID 77200, AI PID 77250 and appeals PID 77301. There was no listener on 8006. The processes had open PostgreSQL connections to the local service on port 5433.
- The root Compose project `just4park` already had `just4park-postgres-1` running, healthy, and mounted on the persistent volume `just4park_pgdata`, but its `5432` port had no host binding. The volume was not modified during inventory.
- `just4park-recovered-postgres-1` owned host port 5433 and volume `just4park-recovered_pgdata`. Its database and volume are preserved separately from `just4park_pgdata`.

## Historical canonical application containers

The seven running app containers below used revision `6b506f23` and loopback host ports 18101–18106; all were left intact for rollback. They had no Compose project label, so retain these exact names and IDs for `docker start` rollback. The GIS poller had no host-published port.

| Service | Container | Container ID | Host port | Mounts to preserve |
| --- | --- | --- | --- | --- |
| User | `j4p-canonical-user-6b506f23-v45` | `9dfb6eeb40e6ef7638bbe155093418aa6af4d504e4f7cbb2f3c8e3d861de4d08` | 18101 | none |
| Public lots | `j4p-canonical-public-lots-6b506f23-v45` | `52900c9dab6afa455b305cac3d484f507848f53cd078a4736d45c2cd7acd2526` | 18102 | `/Users/alon/.aws/just4park-routing` to `/run/aws` read-only |
| Marketplace | `j4p-canonical-marketplace-6b506f23-v45` | `090d97b11f2e5e24287b0c2ec3eb8ac6c5d8321fed14d71df54ac9fb4e937f08` | 18103 | `/Users/alon/Desktop/just4park-canonical-integration-20261207/local-media/listings` to `/app/local-media/listings` |
| AI | `j4p-canonical-ai-6b506f23-v45` | `aa092e377c02d91d8f5cb8b03138d4d13ff873d44c7cb61f0aa9f7cb166a3d0c` | 18104 | none |
| Appeals | `j4p-canonical-appeals-6b506f23-v45` | `562836e1c5aaa98f1d9ba0cc641945da6eec399510af1802e327064c57328fae` | 18105 | none |
| CV | `j4p-canonical-cv-6b506f23-v45` | `c67e73f6412284d47039f57ab3194a8cccddf6ad49ea80a15756a6d3442ff615` | 18106 | none |
| GIS poller | `j4p-canonical-gis-poller-6b506f23` | `5860a052393ca245e4bc7a75b2cc5d3da16bfada26e6c0b01226de1d6587b890` | none | none |

The canonical database container `just4park-local-pg-v31` (ID `66e30fd3fb8953a35b5b3a83496469cea3f420d4754b268efc5b87a147909ef5`) remains running on port 55439 with data volume `just4park-local-v31-pgdata`. Preserve it, as well as the separate recovered database, the old routing credential directory, media files and historical Git branches. No container or volume was deleted.

## Rollback

To restore the previous canonical preview, stop the `devloper` Compose project with `scripts/dev_runtime.sh stop`, start `just4park-local-pg-v31` if it was stopped, then start the seven canonical application containers above by name. Run Vite from the preserved canonical checkout with `J4P_BACKEND_PORT_OFFSET=10100 npm run dev -- --host 127.0.0.1 --port 5199 --strictPort`. Do not attach the canonical frontend to ports 8001–8006.

To restore the former host APIs, stop the `devloper` Compose project, start `just4park-recovered-postgres-1` if it was stopped, and relaunch the recorded Uvicorn entrypoints from `/Users/alon/just4park`. The host `5199` command from this checkout can then be restored. The unrelated `5200` process was never changed.

## Cutover results

Completed 2026-12-09 (Asia/Jerusalem), on the active `devloper` checkout at `ed403fe` with local changes present.

- The controlled root Compose project is `just4park`, rooted at `/Users/alon/just4park`. The frontend is `just4park-frontend-1` on loopback port 5199; user, public-lots, marketplace, AI, appeals and CV services own loopback ports 8001–8006; `just4park-gis-poller-1` is running. All application image labels report revision `ed403fe-dirty`.
- `http://127.0.0.1:5199/` returned HTTP 200 and the app redirected to `/login` in an unauthenticated browser smoke check with no page errors. Each `/health` endpoint on ports 8001–8006 returned HTTP 200. `just4park-postgres-1` is healthy on 5433 and still mounts `just4park_pgdata`. The RAG indexer completed with exit code 0.
- The former host Vite process on 5199 and host Uvicorn processes on 8001–8005 were stopped. The recovered Postgres container is stopped to release 5433; its ID and `just4park-recovered_pgdata` volume are preserved. A new isolated `devloper_runtime_test` database and non-superuser test role were created in the controlled Postgres cluster; pre-existing `just4park` and `just4park_test` databases were not used by the test run.
- The seven historical canonical application containers listed above are stopped, not removed; their IDs are unchanged and their mounts remain attached. The canonical database `just4park-local-pg-v31` remains running on 55439 with `just4park-local-v31-pgdata`. Routing credentials, media, images, volumes and historical Git branches were preserved. Ports 18101–18106 are released.
- Local checks on the source tree: frontend tests **267 passed**; frontend lint and production build passed; Search V2 Playwright tests **2 passed** against `http://127.0.0.1:5199` using deterministic API fixtures; backend tests **926 passed, 10 skipped**; Alembic upgrade and schema check passed; Ruff check/format and MyPy passed. The backend tests used only the newly created `devloper_runtime_test` database.
- The browser bridge was unavailable, so the site smoke check used the project’s headless Playwright runner. The Search V2 browser cases use fixture responses. Frontend Appeals upload and marketplace controls are covered by unit tests; the full backend suite covered the service contracts. No listing, booking, user message, or ticket was created in the application database.
- Live AWS Location and Bedrock authentication and feature calls were not verified. No paid AWS calls were made. Six optional live-model tests were skipped because `ANTHROPIC_API_KEY` was unset; the OCR fixture tests were skipped because their local sample files are absent. Check host and container AWS authentication separately before enabling those live integrations.
- PR #115 already exists with base `main-1` and head `devloper`. The last remote CI run inspected is for old exact head `f071c1f` and failed in Test, Frontend, Typecheck and Lint. Current local commits and changes have not yet received exact-head CI or an independent review; the PR is not ready for promotion. No merge or deployment occurred.
