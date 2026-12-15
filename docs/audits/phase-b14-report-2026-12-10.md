# Phase B14 backend recovery and RDS cutover blocker report

**Date:** 2026-12-10  
**Checkout:** `devloper` at `e987f61`  
**Decision:** **RED for shared RDS cutover.** Local backend availability and the isolated rehearsal passed. Listing metadata and IAM isolation remain blockers, and the booking timestamp migration semantics still need owner review.

## 1. Backend availability

- User Service, Public Lots, Marketplace, AI, Appeals and CV Edge returned HTTP 200 from their health endpoints. The first five reported `db=up`; CV Edge reported `ok`.
- The active frontend on port 5199 returned HTTP 200.
- Public Lots reports `GIS_LOCAL_INGEST_ENABLED=false`, `GIS_S3_LATEST_ENABLED=true` and `S3_ARCHIVE_ENABLED=true`. I did not restart or modify the cloud collector.
- The current backend containers were created by parallel work and use the `compose.rds.yml` runtime overlay. They point to RDS `just4park-dev`. I did not change or restart them. This means the active local app is already using RDS even though this phase does not authorize a new shared cutover.
- The local PostgreSQL container remains stopped with exit code 0. The original `just4park_pgdata` volume remains present and was not started, removed or reused. The original database was not queried because it was stopped; its protected backup contains 12,602 occupancy snapshots. I cannot claim a live count check on the stopped original database.
- The earlier six backend containers exited with code 0, but their old container IDs are gone and the inspected Docker event interval returned no records. The exact cause is unrecoverable from the available Docker state.

## 2. Marketplace migrations

All three revisions are tracked in Git and are not ignored:

| Revision | Parent | Change |
| --- | --- | --- |
| `d3e4f5a601b2` | `c2d3e4f5a601` | Adds `listing_images` and its foreign key, uniqueness constraints and indexes |
| `e4f5a601b2c3` | `d3e4f5a601b2` | Adds nullable `listings.access_instructions` |
| `f5a601b2c3d4` | `e4f5a601b2c3` | Adds non-null `bookings.created_at DEFAULT now()` |

The chain is linear and the isolated database successfully downgraded from `f5a601b2c3d4` to `c2d3e4f5a601` and upgraded back to head. The last migration assigns a migration-time timestamp to existing bookings. Both existing bookings consequently share a timestamp rather than a verified creation time. Do not use this field as historical creation ordering until the Marketplace owner approves a semantics-preserving correction. No migration was applied by this work to shared RDS.

## 3. Isolated database rehearsal

The dedicated project is `just4park-rds-rehearsal-b14`, loopback port 55483, with the new named volume `just4park_rds_rehearsal_b14_data`. The original application volumes were not reused. The image is PostgreSQL 16.16 with pgvector 0.8.6; restored extensions are `vector` 0.8.6 and `btree_gist` 1.7. The restricted runner is not a superuser and owns the rehearsal database.

The current fail-closed database target guard recognizes only the exact B14 project, test database profiles, container, loopback port, current checkout revision and dedicated volume. Alembic and the destructive-test fixture use that identity. Passwords are kept in mode-600 files outside the repository and were not printed.

The original local dump still hashes to:

`03adb45fa62d0dcebb7dfe2924d015ae81395e08af2cab6a3b32e6f688be777b`

The complete restore contains 33 tables (25 `public`, 8 `prediction`), 108 constraints, 85 indexes and 3 sequences. Row totals include 17 users, 8 listings, 933 availability windows, 2 bookings, 12,602 occupancy snapshots and 20 RAG chunks. All indexes are valid, all constraints are validated, and all restored table owners are the restricted runner. A separate restore from the isolated custom-format backup matched all 33 table row counts and deterministic per-table content fingerprints with zero mismatches.

The first restore attempt exposed that the restricted role could not create the `vector` extension or its dependent `rag_chunks` table. I installed the extension as the isolated container administrator, restored the five dependent objects as the restricted role, and completed a clean recovery restore with `pg_restore --exit-on-error`. The only omitted archive entries were comments on the two administrator-owned extensions; no table data or constraints were omitted.

The isolated RDS-source-revision rehearsal (`c2d3e4f5a601` to `f5a601b2c3d4`) passed. Backend test results on the isolated B14 test database:

```text
124 passed, 6 warnings
```

The run covered database target and destructive-test guards, the in-process search/book integration flow, Marketplace booking tests and Search V2 endpoint tests. The six warnings are FastAPI `on_event` deprecations. An earlier rerun correctly failed closed after the checkout revision changed while tests were running; after the isolated container label matched `e987f61`, the full rerun passed. No application container was restarted.

## 4. Read-only data reconciliation

The comparison used the pre-migration isolated restore and a read-only connection through the running User Service. It made no database writes.

- **User:** both sides now have 17 users, with no ID-only records on either side and no conflicts across `email`, `google_sub` or `roles` for shared IDs. A prior local-only user discrepancy is no longer present in the current RDS data. No user insertion is indicated by this comparison.
- **Listings:** all 8 IDs and non-metadata fields match. `vehicle_limits` differs on all 8 rows and `metadata` differs on all 8 rows. This produces 16 field-level conflicts. Do not overwrite or merge those values without the owner’s choice.
- **Availability:** all 933 rows match on listing, start, end, package type and price; there are no unmatched semantic windows. All 933 surrogate IDs differ. No foreign keys reference `availability_windows`; the two booking exclusion constraints are present. A deterministic local-ID-to-RDS-ID mapping was generated.
- **Bookings:** the same 2 IDs and compared fields match, including status and timestamps in the pre-migration backup. The schema contains no booking-history table, so there is no status history to reconcile. The existing database exclusion constraints and concurrent-booking integration tests passed.

The field-level listing values and availability mapping are stored outside the repository with mode 600:

- `/Users/alon/.just4park-backups/phase-b14/listing-metadata-conflicts.json`
- `/Users/alon/.just4park-backups/phase-b14/availability-id-map.json`

The live read-only comparison found no user or booking data changes to apply. The listing conflicts still require owner decisions. I did not run an apply operation against RDS. A deterministic planner and isolated transaction API are in [b14_reconciliation.py](/Users/alon/just4park/scripts/b14_reconciliation.py), with eight unit tests in [test_b14_reconciliation_plan.py](/Users/alon/just4park/tests/test_b14_reconciliation_plan.py). The planner normalizes availability semantics, creates stable UUIDv5 IDs for missing windows, preserves disjoint listing metadata, rejects unique identity collisions and detects booking timestamp/status conflicts and active overlaps. The write API requires an isolated B14 target validator, checks the live database and Compose identity, and refuses any plan containing conflicts before opening a transaction. Nine planner tests pass and Ruff passes. I exercised one synthetic user, listing and availability insert in the isolated B14 test database, then reran an identical source/target plan: it produced zero inserts and row counts remained 1/1/1. These synthetic records remain only in the dedicated B14 test database. No real local or RDS reconciliation changes were applied. The script can write a mode-600 audit JSON with user identity/authentication fields scrubbed and refuses to overwrite an existing report. The protected comparison values and mapping files remain the review artifacts for owner approval.

## 5. IAM and AWS backup evidence

The active IAM caller is user `alon` in account `228281126655`. The `students` group has 14 members and grants the AWS-managed `AdministratorAccess` policy (`Action: *`, `Resource: *`). The inline policies add narrow denies for selected EC2, DynamoDB and Bedrock actions; there is no permissions boundary on the caller.

IAM policy simulation returned **allowed** for all eight checked actions: `iam:CreateRole`, `iam:PutRolePolicy`, `iam:PassRole`, `rds:ModifyDBInstance`, `rds:CreateDBSnapshot`, `secretsmanager:GetSecretValue`, `s3:DeleteObject` and `lambda:UpdateFunctionCode`. This confirms that the current identity is not least-privilege isolated. No IAM policy, user, group, role or account was modified. A dedicated AWS account and separate, scoped deployment and migration roles are the appropriate proposal; actual denial of unrelated principals cannot be verified until those controls exist and are approved.

Read-only RDS backup state: `just4park-dev` is PostgreSQL 16.16, backup retention is 7 days, automated backups are active, encryption is enabled and deletion protection is enabled. `LatestRestorableTime` was `2026-12-10T12:46:49Z`. The existing manual snapshot `just4park-dev-pre-final-cutover-20261210-1127` is available and encrypted. No new snapshot was created.

## 6. Cutover and rollback runbook

Do not run this until the shared database mutation and IAM security approvals are complete.

1. Confirm the final migration revision and approved listing merge decisions. Verify current backup and point-in-time recovery state.
2. Pause every RDS writer, record the pause time and final source watermark, then create and wait for an encrypted manual snapshot:

   ```bash
   aws rds create-db-snapshot \
     --region us-east-1 \
     --db-instance-identifier just4park-dev \
     --db-snapshot-identifier just4park-dev-pre-b14-<UTC-YYYYMMDD-HHMMSS>

   aws rds wait db-snapshot-available \
     --region us-east-1 \
     --db-snapshot-identifier just4park-dev-pre-b14-<UTC-YYYYMMDD-HHMMSS>
   ```

3. Verify the completed snapshot’s status, encryption and KMS key before any approved shared schema or data change. Preserve the local database and its volume.
4. Apply the approved changes once, verify row counts, constraints, sequence values, TLS identity and live application health, then enable one writer set at a time.
5. For rollback after RDS writes begin, pause RDS writers and reconcile every post-cutover RDS write back to the preserved local database before switching application targets. Never simply point the app back to stale local data or restore over RDS writes. Record and verify the reverse-reconciliation watermark before resuming writes.

## 7. Owner decisions still required

1. Approve the merge choice for each of the 16 listing metadata conflicts. The restricted JSON contains the exact compared values.
2. Confirm Marketplace booking timestamp semantics and approve a corrective migration plan for the two historical rows. Issue #59 has the coordination request; no developer response was present at the last check.
3. Approve the AWS security isolation changes, including whether to move this workload to a dedicated account and create scoped deployment and migration roles. The current shared `students` group has effective broad administrative access.
4. Confirm the parallel runtime owner’s intent for the existing all-RDS local runtime before any future target change. This work did not make that target change and did not cut over production writers.

