# Active database migration — authorization request (2026-12-08)

## Target
- Database: `just4park` on container `just4park-recovered-postgres-1` (host port 5433)
- Current Alembic revision: `a4c2e1d8f907`
- Target revision: `b7c9d1e4f602` (canonical head)

## Pending migrations (3)

1. **`7e3a9c5d1b2f` — prevent driver booking overlap**
   - Replaces `bookings_no_overlap` exclusion constraint to include `held` status
   - Adds new `bookings_driver_no_overlap` exclusion constraint
   - Pre-flight check: 0 existing overlapping rows for both constraints (1 confirmed + 1 cancelled booking only).

2. **`a8f1d3c6e902` — versioned parking tariffs**
   - Additive only: creates `parking_operators` and `parking_tariffs` tables + 1 index.
   - No changes to existing tables.

3. **`b7c9d1e4f602` — monthly listing package**
   - `ALTER TYPE package_type ADD VALUE IF NOT EXISTS 'monthly'`. PG 16 supports this inside a transaction.

## Rehearsal evidence

Performed against `just4park_rehearsal_20261208`, restored from `/tmp/just4park_backup_20261208.dump` (SHA256 `fd2929962f50a4ef99678eac4d612c336dfe30d6fd2cb71997fee0f7d34d48af`, 167 TOC entries, 4.1 MB).

| Check | Before | After |
|---|---|---|
| Alembic revision | a4c2e1d8f907 | b7c9d1e4f602 |
| `occupancy_snapshots` count | 37794 | 37794 (preserved) |
| `bookings` count | 2 | 2 (preserved) |
| `users` count | 27 | 27 (preserved) |
| `public_lots` count | 145 | 145 (preserved) |
| `parking_operators` table | absent | present (empty) |
| `parking_tariffs` table | absent | present (empty) |
| `package_type` enum | hourly/daily/nightly | +monthly |

## Backup
- Path (in container): `/tmp/just4park_backup_20261208.dump`
- Format: pg_dump custom (`pg_restore` readable)
- Verified readable, 178 TOC lines

## Rollback

```sh
# restore from backup if needed
docker exec just4park-recovered-postgres-1 psql -U postgres -c "DROP DATABASE IF EXISTS just4park_pre_migration;"
docker exec just4park-recovered-postgres-1 psql -U postgres -c "ALTER DATABASE just4park RENAME TO just4park_pre_migration;"
docker exec just4park-recovered-postgres-1 psql -U postgres -c "CREATE DATABASE just4park;"
docker exec just4park-recovered-postgres-1 pg_restore -U postgres -d just4park --no-owner --no-privileges /tmp/just4park_backup_20261208.dump
```

Downgrade path (reversible): each migration ships with a verified `downgrade()`.

## What this request authorizes
- Running the 3 migrations above against the active `just4park` database.
- Does **not** authorize any data write, re-seed, service restart, or activation on `127.0.0.1:5199`.
- Does **not** authorize destroying the backup.

## Required owner response
- **APPROVE** — I apply the migrations and verify counts; re-report.
- **REQUEST CHANGES** — name what to change.
