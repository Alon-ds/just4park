# RDS migration and local runtime cutover audit — 2026-12-10

## Scope and status

- Repository: `/Users/alon/just4park`, branch `devloper`. No branch switch, merge, push or production deployment was performed.
- The active local application services were migrated to the existing `just4park-dev` RDS instance in `us-east-1`. This is a local development runtime cutover, not a production deployment.
- The original local PostgreSQL container and `just4park_pgdata` volume remain running and intact. No local database, row, Docker volume, historical data, branch or unrelated AWS resource was deleted.
- AWS master credentials and application passwords were never printed, logged or added to Git. The master secret was accessed only through the approved `asm-exec` runtime substitution. The app password is held in a mode-0600 file beneath the mode-0700 `/Users/alon/.just4park-secrets` directory and mounted read-only.
- Parallel GIS archive configuration changes were preserved.

## Compatibility and final snapshot

- RDS `just4park-dev`: PostgreSQL 16.16, encrypted storage, `db.t4g.micro`; local source PostgreSQL is 16.16. RDS extensions are `vector` 0.8.6 and `btree_gist` 1.7. The vector cosine-distance compatibility check matched local pgvector 0.8.7.
- CloudFormation validation with cfn-lint 1.62.0 completed without findings for the checked regions. No infrastructure was deployed as part of that validation.
- Effective TLS enforcement was verified: hostname-checked asyncpg TLS using the RDS CA connected; an `sslmode=disable` connection was rejected with `no pg_hba.conf entry ... no encryption`.
- The final source snapshot was taken with application database writers paused. `/tmp/just4park-final-20261210.dump` is a custom-format dump, 4,084,578 bytes, mode 0600, SHA-256 `87c189e159bfb85b3f407daaa36b31d6559d148b01ba11065862dd6d1547f49b`.
- The snapshot restored in a separate isolated RDS validation database first. Its 24 table counts and deterministic content hashes matched the paused local source before the same snapshot was restored to the intended `just4park` database.

## Data integrity evidence

- Final RDS `just4park` has all 24 application tables. Every table count and deterministic row-content hash matched the paused local source; mismatch count was zero.
- Alembic revision is `c2d3e4f5a601`. There are 65 indexes, 65 validated constraints and 3 sequences. Index definitions and sequence values match. Two validated CHECK constraint definitions deparse with different varchar/text cast notation between PostgreSQL source and target; names/types match and existing rows satisfy both. This is a catalog rendering difference, not a row or constraint validation failure.
- Appeal document records and encrypted byte payloads were included in the table-level content verification. No personal row contents are reproduced in this audit.
- The local source database and volume remain available for rollback.

## Restricted application role and secure connection

- Runtime role `just4park_app` was created with login enabled and `SUPERUSER`, `CREATEDB`, `CREATEROLE`, and `BYPASSRLS` disabled. It has application schema access, CRUD on application tables, required sequence privileges and function execution. Default privileges for objects created by `j4p_admin` were configured.
- The application password is supplied through `DATABASE_PASSWORD_FILE`, never embedded in the committed database URL or Compose environment. CA verification uses `ssl.create_default_context(cafile=...)`, hostname verification and certificate validation. Alembic uses the same TLS connection arguments.
- `compose.rds.yml` is owner-local and ignored by Git. It removes local PostgreSQL startup dependencies from app services and retains the local database service behind the `local-db` profile. Pool sizing is 2 connections plus 1 overflow for the small RDS instance.

## Runtime verification

- Database-dependent containers were recreated against RDS: User, Public Lots, Marketplace, AI, Appeals and CV Edge. The frontend stayed on the root Compose runtime.
- Inside each backend container, connection identity reported database `just4park`, role `just4park_app`, and non-superuser status. Service health checks on ports 8001–8005 reported healthy/database up; CV Edge on 8006 reported healthy; frontend port 5199 returned HTTP 200.
- Public Lots read the S3 GIS manifest and Parquet archive through its running application path: 94 records were parsed and reconciled against RDS occupancy rows. A forced connection invalidation was followed by successful reconnection to `just4park`.
- The RDS GIS watermark/outbox state matched the source at migration. Cloud S3 archival continued on the already-active Scheduler. The local poller is not part of the RDS runtime.
- The existing application test suite was not re-run as a substitute for full product acceptance. Remaining end-to-end acceptance checks include existing-user authentication, an actual appeal/document access flow, full search/prediction behavior, and AWS Location routing. No paid AWS Location or Bedrock invocation was made. Therefore live acceptance is partial.

## IAM isolation blocker

The AWS identity used for this work is a member of the `students` IAM group, which contains 14 principals and has the AWS managed `AdministratorAccess` policy (`Action: "*", Resource: "*"`). The RDS-managed master secret has no resource policy. Therefore the other group principals can obtain administrative access to the secret and can alter RDS/network/IAM controls. The application runtime itself uses only `just4park_app` and does not mount or receive master credentials, but the shared account does not provide adequate administrative isolation for sensitive database contents.

No account-wide IAM membership, policy, secret, security-group or RDS changes were made to attempt to remediate this. The instance and local app remain available, but the migration cannot be certified as meeting the requested security isolation until an owner-approved isolated AWS identity/account boundary is established and verified.

## Safe rollback

1. Keep all database writers paused while deciding rollback. Do not delete or overwrite either database.
2. Record an RDS snapshot/consistent export under an owner-approved protected location before discarding any post-cutover writes. No full database backup was uploaded to S3 during this migration.
3. For a local rollback, recreate the six application services with the original local Compose configuration and its original private overrides, remove the RDS overlay, and confirm their database identity is the preserved local `just4park` database before accepting writes.
4. RDS may have accepted writes after cutover. Reconcile those rows/events into local PostgreSQL using a reviewed, idempotent replay or restore plan before resuming local writes; simply switching the URL would lose those new RDS writes. Keep RDS intact until reconciliation and validation finish.
5. Verify service health, database identity, authentication, appeal/document access and GIS archive/watermark state after either direction of cutover. Retain the local volume and all backup evidence.

## Reproducibility notes

- Runtime overlay: `compose.rds.yml` (owner-local, ignored).
- CV local-image overlay: `Dockerfile.cv.rds`.
- Connection settings and TLS implementation: `services/shared/config.py`, `services/shared/database.py`, and `alembic/env.py`.
- Connection tests: `tests/shared/test_database_connection.py`.
- Local backup and certificate paths are outside the repository and intentionally omitted from Git.
