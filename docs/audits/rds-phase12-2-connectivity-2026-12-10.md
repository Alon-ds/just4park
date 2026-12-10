# Phase 12.2 - RDS Connectivity Restored

**Date:** 2026-12-10  
**Workspace:** `/Users/alon/just4park`  
**Branch:** `devloper`  
**Decision:** **Not ready for full RDS application cutover/acceptance.** TCP and secure RDS connectivity work from the running containers, but User Service and Marketplace still use the preserved local PostgreSQL target, the current checkout has three newer uncommitted Alembic revisions than RDS, and no authenticated live Search V2 session was available for Search, prediction, or paid route acceptance.

## RDS connection and security checks

- `just4park-dev` is available in `us-east-1`, PostgreSQL 16.16, database `just4park`, port 5432. The RDS endpoint was read from the live instance description. It is currently `PubliclyAccessible=true`; the owner-provided stack result restricts inbound TCP/5432 to the current public IP `/32`.
- TCP connection from every running application container to the RDS endpoint succeeded: User Service, Public Lots, Marketplace, AI, Appeals, CV Edge, and Frontend. This validates the current IP/Security Group path from Docker, but TCP reachability alone does not mean an app is configured to use RDS.
- Four backends opened fresh authenticated connections to RDS using the existing password-file/CA-file runtime path: Public Lots, AI, Appeals, and CV Edge. Each connected as `just4park_app`, negotiated TLS 1.3 with `TLS_AES_256_GCM_SHA384`, and used a Python SSL context with certificate verification and hostname checking enabled (equivalent to `verify-full`). No password or API key was printed or retrieved into the report.
- A no-credential, non-TLS probe from Public Lots was rejected with `no pg_hba.conf entry ... no encryption`. AWS `DescribeDBParameters` returned `rds.force_ssl=1` for the active DB parameter group, and the RDS instance reported that group `in-sync`. A SQL `SHOW rds.force_ssl` probe returned “unrecognized configuration parameter”; the negative non-TLS connection test and AWS parameter-group value provide the enforcement evidence.
- The authenticated `just4park_app` role has `rolsuper=false`, `rolcreaterole=false`, `rolcreatedb=false`, and `rolreplication=false`.

## Service targets and health

All application health URLs returned HTTP 200 during this check. The database identity behind two green health checks does not match RDS:

| Service | Health | Actual database connection |
| --- | --- | --- |
| User Service (8001) | 200, `db=up` | Local PostgreSQL, role `postgres`, TLS off |
| Public Lots (8002) | 200, `db=up` | RDS, role `just4park_app`, verified TLS 1.3 |
| Marketplace (8003) | 200, `db=up` | Local PostgreSQL, role `postgres`, TLS off |
| AI Service (8004) | 200, `db=up` | RDS, role `just4park_app`, verified TLS 1.3 |
| Appeals (8005) | 200, `db=up` | RDS, role `just4park_app`, verified TLS 1.3 |
| CV Edge (8006) | 200 | RDS, role `just4park_app`, verified TLS 1.3 |
| Frontend (5199) | 200 | No direct database connection |

The User Service and Marketplace containers have no mounted RDS password/CA files in their current runtime and connect to the Compose `postgres` service. This phase did not change their database target or restart them, preserving the concurrent work in progress. Their health checks therefore do not establish RDS readiness.

## RDS schema and migrations

- RDS reports PostgreSQL 16.16, `vector` 0.8.6, and `btree_gist` 1.7. The public schema contains 23 application base tables (plus `alembic_version`).
- RDS `alembic_version` is `c2d3e4f5a601`.
- The current `devloper` checkout's Alembic head is `f5a601b2c3d4`, with three newer Marketplace revisions: `d3e4f5a601b2`, `e4f5a601b2c3`, and `f5a601b2c3d4`. These migration files and Marketplace changes are uncommitted parallel work. No migration was applied to RDS.
- The RDS archive outbox contains 37 archived cycles / 3,481 records. The watermark also reports 37 batches / 3,481 records / 3,481 snapshots, so outbox and watermark totals agree. No `GIS S3 archive worker unavailable` or `GIS S3 archive failed` lines appeared in the last 20 minutes, and Public Lots reports `db=up`; the prior connection timeout is not currently reproduced.

## Search V2, prediction, and Amazon Location

- The live `POST /v1/lots/search/v2` probe returned HTTP 401 with `UNAUTHENTICATED` / `Authentication required`. The endpoint requires `get_current_user`; no authenticated browser session or approved test identity was available. I did not use the development-login route or inject a fake token. Therefore no authenticated live Search V2, prediction, or route request was made.
- Public Lots runtime flags: Search V2 routing enabled; per-day route budget 2,000; Location API key file configured and present. The key itself was not read or printed. No Amazon Location requests were sent, so no route charges were incurred. Existing Playwright route tests use mocked provider responses and verify UI behavior only.
- Prediction mode is `experimental_preview`; `PREDICTION_RELEASE_GATE_PASSED=false`; a model version is configured. Production prediction acceptance is not established. No prediction algorithm or release gate was changed.
- Browser end-to-end suite, Chromium against the active site at port 5199: 36 tests passed for smoke, Search V2 UI, and offline journeys. These tests stub service APIs and route providers. The first run found a stale-data assertion that expected “available now”; I updated the assertion to expect unknown current status plus the stale warning, then reran successfully.

## Local history and collector

- Read-only local PostgreSQL query still reports 12,602 `occupancy_snapshots`; latest `fetched_at` is `2026-12-10T07:05:39.437218Z`, unchanged from Phase 11.2. No new local occupancy history is accumulating.
- The AWS GIS collector and its production schedule were not changed or restarted. Local PostgreSQL and all Docker volumes were preserved.

## Permanent public-IP solution proposal

The current one-IP `/32` rule is a temporary workstation access method. Prefer an existing organization VPN if available. Otherwise, prepare an AWS Client VPN connection into the RDS VPC, using authenticated users/groups, a narrowly scoped route/authorization rule, and a dedicated Client VPN security group referenced only by the RDS security group for TCP/5432. Keep `sslmode=verify-full` / CA hostname validation. After private access is proven from the Mac and application containers, remove public access and the workstation `/32` rule. AWS documents that Client VPN endpoint security groups can be referenced by resource security groups to grant access to specific VPC resources ([Client VPN authorization and security groups](https://docs.aws.amazon.com/vpn/latest/clientvpn-admin/client-authorization.html), [Client VPN security group behavior](https://docs.aws.amazon.com/vpn/latest/clientvpn-admin/how-it-works.html)).

No VPN, VPC, Security Group, RDS, or other AWS resource was changed. Client VPN is a paid service; check current regional pricing and obtain a cost decision before creating any new endpoint.

## Readiness blockers and next checks

1. Reconcile User Service and Marketplace runtime configuration with the intended RDS target without overwriting their concurrent edits; then verify their authenticated TLS connection identities.
2. Have the owner/database engineer decide whether the three uncommitted Marketplace migrations should be promoted to the shared branch and applied to RDS. Do not apply them while their parallel work is uncommitted.
3. Use an authorized signed-in test account/session to submit a real Search V2 request. Verify prediction output under its configured experimental mode and run one driving plus one walking route through the authenticated route. No auth or budget guard should be bypassed.
4. Recheck all backend health and archive logs after those changes. Keep the GIS collector untouched.

## Change boundaries

This phase did not modify the RDS schema, DB targets, passwords, Compose runtime, security groups, or AWS resources, and did not restart any service. Local PostgreSQL and Docker volumes remain intact. No merge or push was performed. The only file edits made during this phase are this report and the Search V2 browser-test assertion for stale occupancy; concurrent Compose and Marketplace changes were preserved.
