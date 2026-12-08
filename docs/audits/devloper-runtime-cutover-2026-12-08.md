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

Pending runtime start and end-to-end verification. Update this section only with observed container labels, health responses, feature calls and stopped-container states.
