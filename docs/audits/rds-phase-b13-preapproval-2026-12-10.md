# Phase B13 RDS preapproval audit

**Date:** 2026-12-10  
**Workspace:** `/Users/alon/just4park`  
**Branch:** `devloper` at `c63666c`  
**Decision:** **RED for cutover.** Safe inspection and local backup are complete. Do not migrate schemas, reconcile rows, pause active writers, or switch service targets until the owner approves the exact change window and reconciliation plan.

## Runtime and service database targets

The checkout was clean at the start of this audit. The root Compose project is `just4park`, sourced from this checkout, and the preserved local PostgreSQL volume remains attached. No service was restarted.

| Service | Health | Current database target | Database role |
| --- | --- | --- | --- |
| User Service, port 8001 | HTTP 200, `db=up` | Local Compose PostgreSQL | `postgres` |
| Public Lots, port 8002 | HTTP 200, `db=up` | RDS `just4park-dev` | `just4park_app` |
| Marketplace, port 8003 | HTTP 200, `db=up` | Local Compose PostgreSQL | `postgres` |
| AI Service, port 8004 | HTTP 200, `db=up` | RDS `just4park-dev` | `just4park_app` |
| Appeals, port 8005 | HTTP 200, `db=up` | RDS `just4park-dev` | `just4park_app` |
| CV Edge, port 8006 | HTTP 200 | RDS `just4park-dev` | `just4park_app` |
| Frontend, port 5199 | HTTP 200 | No direct database connection | - |

The table is an earlier health sample in this audit. At final verification, all six backend containers were stopped with exit code 0 between `2026-12-10T11:24:37Z` and `2026-12-10T11:24:44Z`; the frontend still returned HTTP 200 and the local PostgreSQL container remained healthy. The exit cause is unverified. No backend or database container was restarted.

The green health checks for User Service and Marketplace prove connectivity to local PostgreSQL, not RDS readiness. Their live connection URLs name the Compose `postgres` host and `postgres` role. Four backend containers connect to RDS. RDS connections report database `just4park`, role `just4park_app`, and TLS 1.3 (`TLS_AES_256_GCM_SHA384`). The application role has `rolsuper=false`, `rolcreaterole=false`, `rolcreatedb=false`, `rolreplication=false`, and `rolbypassrls=false`; it has SELECT, INSERT, UPDATE, and DELETE grants over 24 public tables.

Running write-capable application paths currently target two different databases. User Service writes authentication/profile records, routines, and saved locations to local PostgreSQL. Marketplace writes listings, availability windows, quotes, and booking/payment records to local PostgreSQL; `MARKETPLACE_REQUEST_BOOKING_ENABLED=false`. On RDS, Public Lots has S3 archive enabled and local GIS ingestion disabled; its ingestion, gate-counter, tariff, and archive watermark paths can write. Appeals has appeal/document/draft write routes, and CV Edge has a gate-event path. The scheduled GIS collector is a separate writer under Engineer A's ownership and was not inspected or changed. AI is in `experimental_preview`, `PREDICTION_RELEASE_GATE_PASSED=false`, and `PREDICTION_SHADOW_LEDGER_ENABLED=false`. These services have live read paths to their configured database; endpoint health returned HTTP 200.

The RDS parameter group reports `rds.force_ssl=1` and `in-sync`. A live non-TLS connection rejection was recorded in the Phase 12.2 audit. RDS remains publicly accessible, with TCP/5432 ingress restricted to one owner-provided IPv4 `/32`; no IPv6 or security-group source rule was present.

## IAM and secret isolation

Read-only IAM inspection confirms the current AWS IAM user belongs to the `students` group, which has 14 members and the AWS managed `AdministratorAccess` policy. The user also has a `deny-bedrock-above-sonnet` policy, which does not remove the group's administrative grant. The RDS-managed master secret is active, rotation is enabled, and no resource policy or customer-managed secret KMS key was reported. No secret value was retrieved. The four RDS application containers use only the `just4park_app` role and do not mount the master secret. That role is non-admin but has CRUD on all 24 public tables, so permissions are shared across services rather than table-scoped per service. Account-level IAM isolation for the database contents is not established while this shared group retains administrator access.

## Read-only data reconciliation

The local database has 25 public base tables, 70 indexes, 69 validated constraints, and Alembic revision `f5a601b2c3d4`. RDS has 24 public base tables, 65 indexes, 65 validated constraints, and revision `c2d3e4f5a601`. Both run PostgreSQL 16.16 and `btree_gist` 1.7. Local pgvector is 0.8.7 and RDS pgvector is 0.8.6. Neither database has unvalidated constraints. The three observed sequence values match between the databases.

Whole-table SHA-256 fingerprints were computed inside both database processes. For the four differing tables, shared-column row comparisons were also performed using in-process digests. No user, document, token, credential, or other row contents were returned.

| Table or set | Local | RDS | Result |
| --- | ---: | ---: | --- |
| `users` | 17 | 16 | Sixteen rows match on common columns; one local-only primary key; no RDS-only primary key. |
| `listings` | 8 | 8 | Same eight primary keys. All eight `metadata` values differ; other common fields match. Local also has nullable `access_instructions`, absent on RDS; all eight values are null. |
| `availability_windows` | 933 | 933 | Surrogate primary keys differ for all rows, but all 933 records match on listing, start/end, package type, and price. No semantic-only records on either side. |
| `bookings` | 2 | 2 | Both primary keys and common fields match. Local has a newer `created_at` column absent on RDS. |
| `listing_images` | 0 | Table absent | Local schema has the new table; no image records exist locally. |
| `alembic_version` | `f5a601b2c3d4` | `c2d3e4f5a601` | Local schema is three revisions ahead. |
| Other common tables | Same counts | Same counts | Full row fingerprints matched across the remaining 19 RDS tables, including appeals, appeal documents, routines, saved locations, GIS outbox/watermark, and occupancy. |

The occupancy history count is 12,602 locally and 12,602 on RDS. The local latest `fetched_at` remains `2026-12-10 07:05:39.437218+00`, unchanged from the previous audit. GIS Lambda/S3 ownership remains with Engineer A; this audit did not inspect or change its runtime.

**Reconciliation implication:** neither database is a safe blanket source for every table. Preserve the local-only user and listing metadata changes for owner review. Availability rows can be joined semantically without relying on their regenerated IDs, but the selected primary-key mapping and reference checks still need approval. Do not replace either table wholesale.

## Marketplace migration review and isolated-test gate

The migration chain on the clean `devloper` head is:

1. `c2d3e4f5a601` -> `d3e4f5a601b2`: create `listing_images`, its foreign key, unique constraints, and indexes.
2. `d3e4f5a601b2` -> `e4f5a601b2c3`: add nullable `listings.access_instructions`.
3. `e4f5a601b2c3` -> `f5a601b2c3d4`: add non-null `bookings.created_at` with a `now()` server default.

The revisions are tracked in commit `d3c2d3d`; the worktree has no uncommitted Marketplace migration changes. A coordination checkpoint was posted to engineering issue #59 asking the Marketplace developer to confirm the migration semantics and any active parallel work. The two local booking rows currently have the same `created_at` value (`2026-12-10 09:39:46.430243+00`), consistent with a migration-time default rather than original creation times. Applying this revision to RDS would similarly stamp existing RDS bookings with migration-time values unless the developer confirms an acceptable backfill strategy.

No Alembic migration or manual DDL was run. The repository guard permits migration rehearsals only against an exact, approved Compose identity. Its designated Sprint 11 rehearsal DB currently carries image source label `13c493b-dirty`, not the checkout revision `c63666c`, and has a persistent named volume. The guard would reject it, and using it could disturb unrelated pricing work. No other running database matched the repository's migration-rehearsal allowlist. I did not bypass or weaken the guard. Upgrade/downgrade and full isolated restore validation remain unverified.

## Backup and recovery

- Current RDS automated backups are active, encrypted, and retained for seven days. The current restore window reported by RDS spans `2026-12-10T04:27:58Z` through `2026-12-10T10:51:44Z` at inspection time. Deletion protection is enabled. RDS is single-AZ (`MultiAZ=false`).
- No manual RDS snapshot exists. Before shared schema or data changes, propose creating one encrypted manual snapshot and wait for it to become `available`. No snapshot was created.
- A fresh local custom-format dump was written outside the repository to `/Users/alon/.just4park-backups/phase-b13/just4park-phase-b13-local-20261210.dump`, mode `0600`, size 4,087,879 bytes, SHA-256 `03adb45fa62d0dcebb7dfe2924d015ae81395e08af2cab6a3b32e6f688be777b`. `pg_restore --list` successfully read its archive directory and found 33 table-data entries. This is a consistent local database snapshot, not a cross-database point-in-time snapshot. It was not uploaded to S3. A full restore was not attempted because no currently approved isolated target matched the migration guard.
- Recreate this local dump after the owner-approved writer pause immediately before reconciliation; the current local database remains writable, so this artifact will become stale as application data changes.

## Acceptance and remaining evidence

At the initial check, all health endpoints and the frontend returned HTTP 200, but the two local-target services were not RDS-ready. At final check, all six backend containers had stopped; the frontend remained HTTP 200 and PostgreSQL remained healthy. There is no authorized authenticated test account/session in this checkpoint. Live authenticated login, user profile/preferences, Search V2, Marketplace booking, and appeal/document E2E have not been demonstrated. The previously reported 36 Playwright tests used mocked service/provider responses and do not establish live RDS integration. No paid Location or Bedrock calls were made.

The current prediction release gate remains disabled per the prior checkpoint; this audit made no prediction configuration or algorithm changes. The actual live Search V2 request remains blocked on an authorized test session.

## Private connectivity and cost comparison

AWS read-only discovery in `us-east-1` found no Client VPN endpoint, no EC2 instance in the RDS VPC, and no SSM-managed instance in that VPC. An organization VPN external to this AWS account was not discoverable from these checks.

- Existing owner-IP `/32` access is the only verified current workstation route and adds no new VPN resource cost; it requires owner updates when that public IP changes.
- Session Manager sessions on EC2 have no additional Session Manager usage charge, but no suitable managed EC2 relay currently exists in the RDS VPC. Adding one would add EC2, storage, and possibly public IPv4 charges.
- AWS Client VPN would require new paid resources. Using the AWS pricing-page example rates for a 30-day month (720 hours), one endpoint at $0.10/hour plus one client connection at $0.05/hour is about **$108/month**, before data transfer, connection logging, and public IPv4 charges. The VPC public IPv4 rate is $0.005/address-hour, or $3.60 per continuously billed address per 30-day month. These are estimate inputs, not an account quote; confirm us-east-1 pricing and address/association counts before provisioning. No VPN or relay was created.

Sources: [AWS Client VPN pricing](https://aws.amazon.com/vpn/pricing/), [AWS Systems Manager pricing](https://aws.amazon.com/systems-manager/pricing/), [Amazon VPC public IPv4 pricing](https://aws.amazon.com/vpc/pricing/).

## Proposed next-phase sequence and approval items

1. Marketplace developer confirms `bookings.created_at` backfill semantics and approves the three migration revisions for rehearsal. Provide an approved current-head isolated DB identity using tmpfs or another explicitly guarded target; then run upgrade, constraints/index checks, existing-record checks, and downgrade/rollback on that target.
2. Owner chooses the source for the one local-only user and each of the eight differing listing metadata records, and approves the availability-window ID mapping. Preserve all rows and document field-level decisions before writing.
3. At an owner-approved window, pause both local and RDS application writers together with Engineer A's GIS writer coordination. Recreate the local snapshot and create the proposed RDS snapshot before shared changes.
4. Apply only the reviewed Marketplace revisions to RDS, reconcile approved user/Marketplace changes, and verify table counts, row fingerprints, FKs, unique constraints, indexes, and sequences. Do not dual-write.
5. Recreate only User Service and Marketplace with the existing local RDS Compose overlay, password-file mount, CA bundle, hostname verification, and non-admin `just4park_app` role. Preserve local PostgreSQL and its volume for rollback.
6. Run authenticated user and Marketplace flows against RDS with an authorized test account and isolated records. Then request final owner approval for the service target cutover. Keep RDS as the rollback source of truth after any post-cutover writes; rollback must replay/reconcile those writes before local writers resume.

No RDS data/schema writes, target changes, writer pauses, service restarts, AWS resource changes, local row deletions, volume changes, branch changes, merge, or push occurred in this audit. The only created artifact is the private local dump and this report; the coordination note was posted to issue #59.
