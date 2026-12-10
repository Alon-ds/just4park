# Final local RDS cutover, 2026-12-10

## Result

The active `devloper` Compose application now uses RDS `just4park-dev` for all six backend services. The local `just4park-postgres-1` container was stopped cleanly after acceptance checks. Its `just4park_pgdata` volume remains attached and intact. No other Docker project was stopped.

The ignored local `.env` now places `compose.rds.yml` last in `COMPOSE_FILE` and contains only non-secret RDS interpolation settings. RDS passwords remain in protected files outside Git. Effective Compose configuration selected `just4park_app`, password-file mounting, and the CA bundle for all six database-backed services. Direct SQL from each running container, repeated after local PostgreSQL stopped, returned `just4park_app` and `pg_stat_ssl.ssl=true`. Ports 8001–8006 and frontend port 5199 returned HTTP 200 after cutover.

## Backups and reconciliation

- Local custom-format dump: `/Users/alon/.just4park-backups/phase-b13/just4park-final-local-20261210T112554Z.dump`, mode 0600, 4,087,877 bytes, SHA-256 `27c6c395e064b80165cfaa03c828ea2b8f2acf7e70718edb375ce02a6050041f`. `pg_restore --list` succeeded. The dump was not uploaded to S3.
- Encrypted manual RDS snapshot: `just4park-dev-pre-final-cutover-20261210-1127`; `available`, 100% complete before RDS writes.
- All application writers were stopped during the snapshot and reconciliation. RDS migrated transactionally from `c2d3e4f5a601` to `f5a601b2c3d4` through an exact-target Alembic guard, with CA-verified TLS and a protected admin secret resolved at runtime. The new `listing_images` table received app-role CRUD grants.
- Reconciliation inserted one local-only user, added the local `gallery_image_urls` metadata key to each of eight existing listings without changing shared keys, and preserved the local `created_at` values for two bookings. No rows were deleted. The 933 availability windows were semantically identical; their unrelated surrogate IDs were left as-is.
- Post-merge comparison found all 25 tables equal in content except those availability surrogate IDs. Both databases had 32 validated foreign keys, zero unvalidated constraints and Alembic `f5a601b2c3d4`. The three sequence observations matched (`gis_archive_watermark_id_seq` was reported as null by `pg_sequences` on both sides).

## GIS and acceptance

The local GIS poller had exited with code 137 and `OOMKilled=false`; the exact SIGKILL source is not established by available Docker state. It was not restarted because the active AWS collector would duplicate collection. EventBridge schedule `just4park-gis-every-10min` was enabled at `rate(10 minutes)` and targeted the active `just4park-gis-collector` Lambda. CloudWatch showed successful cycles scheduled 11:23:11 and 11:33:11 UTC, exactly 600 seconds apart. Their raw and Parquet S3 objects existed as four versioned objects, with cycle IDs and SHA-256 metadata matching the collector logs. The local poller remains disabled by Compose profile.

Browser smoke checks on port 5199 covered a successful existing demo-account login, search, booking, appeals and profile pages with zero JavaScript/API errors. Authenticated APIs returned HTTP 200 for profile, public-lot search, Marketplace search (five results), bookings and appeals; Search V2 returned three recommendations with an `arrival_prediction` field and `routing_active=false`. An existing appeal was read through the API and opened in the browser using a temporary owner-scoped test JWT, without logging its contents. That JWT and temporary smoke scripts were removed. No payment, municipal submission, paid Bedrock inference, or data-changing end-to-end booking was executed.

Focused verification: database target guard tests 24 passed; Ruff and `git diff --check` passed. Branch remained `devloper`; no push, merge or deployment was performed. During the work, HEAD advanced from `c63666c` to `e50cb23` in the shared checkout. The latter commit contains the migration guard, its test and the prior audit; the rebuilt backend image copies of the guard and Alembic environment matched the checkout byte-for-byte, although the container revision label is `unknown`.
