# Appeals runtime topology

Audit date: 2026-12-08. Read-only inventory; no containers or processes were restarted or queried over HTTP.

## Intended active-root topology

`docker-compose.yml` maps `appeals-service` to container port 8005 and host port 8005, sharing PostgreSQL service `postgres:5432`; the active-root Compose database mapping is host 5433 to container 5432. `frontend/vite.config.ts` maps `/api/appeals` to 8005. Historical deployed Vite configuration uses 5199 with service ports 18101–18106, but current active-root policy says those historical targets are not authoritative.

## Observed inventory

| Port | Observed listener/container | Source or ownership evidence | Assessment |
|---|---|---|---|
| 5199 | Node PID 30794 | exact root not independently confirmed in this pass | Active Vite-like listener; source revision unverified |
| 8001 | Python PID 76951 | command line/source not inspected | Native service listener |
| 8002 | Python PID 87048 | command line/source not inspected | Native service listener |
| 8003 | Python PID 77200 | command line/source not inspected | Native service listener |
| 8004 | Python PID 77250 | command line/source not inspected | Native service listener |
| 8005 | Python PID 77301 | command line/source not inspected | Native Appeals candidate; not probed |
| 18101–18106 | `j4p-canonical-*` Docker containers | labels/image tag `6b506f23`, historical runtime naming | Historical; intentionally not queried or changed |
| 5433 | `just4park-recovered-postgres-1` | Compose project config labels point to historical Desktop checkout | Historical DB runtime; intentionally not queried or changed |
| 5432 | multiple private Docker DBs | `docker ps` shows several isolated test/demo DBs | Not treated as application database |

`docker compose ps` from `/Users/alon/just4park` displayed only `just4park-postgres-1`, healthy and not host-published in that observed listing. It did not show an active-root appeals container. Several unrelated isolated DB containers were present; none were modified.

## Result

There are multiple candidate Appeals runtimes and at least one active-root host process, but this report does not establish which answers user traffic. Source SHA, port routing, DB identity, health readiness, and request proxy correctness require a controlled source-policy-approved runtime verification. The historical runtime is not a valid target under current `AGENTS.md`.
