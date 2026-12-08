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

Two copies, both verified to the same SHA-256 and TOC contents:

| Copy | Location | Purpose |
|---|---|---|
| In-container | `just4park-recovered-postgres-1:/tmp/just4park_backup_20261208.dump` | Convenience for in-container `pg_restore` |
| **Durable** | `/Users/alon/backups/just4park/just4park_backup_20261208.dump` (mode `0600`) | Disaster-recovery copy outside the container |

- Format: pg_dump custom (`pg_restore` readable)
- SHA-256: `fd2929962f50a4ef99678eac4d612c336dfe30d6fd2cb71997fee0f7d34d48af`
- Size: 4,095,897 bytes
- TOC entries: 167
- Round-trip verified: external copy re-read into container, SHA preserved, `pg_restore -l` parses it.

Keep both copies. The in-container copy can be lost on container restart or disk cleanup; the durable copy is the real recovery artifact. Neither copy is committed to git — backups contain private data.

## Rollback (safe, non-destructive)

**Principle**: never drop or rename the active database. Restore into a uniquely named recovery database, validate it, and then switch the application's connection string once validation is green. Only after that, and only once no caller still points at the original database, can the original be retired by renaming (never dropped) — and even that requires a separate owner authorization.

### Step 1 — Create a fresh dump of the current state (post-migration)

Captures any writes that happened after the pre-migration backup. Do **not** skip this: the live DB has a GIS poller writing every 2 min.

```sh
POST_TS=$(date -u +%Y%m%dT%H%M%SZ)
docker exec just4park-recovered-postgres-1 pg_dump -U postgres -Fc just4park \
  -f /tmp/just4park_post_migration_${POST_TS}.dump
docker cp just4park-recovered-postgres-1:/tmp/just4park_post_migration_${POST_TS}.dump \
  /Users/alon/backups/just4park/
```

### Step 2 — Restore the pre-migration backup into a uniquely named recovery DB

```sh
RECOVERY_DB=just4park_rollback_${POST_TS}
docker exec just4park-recovered-postgres-1 psql -U postgres -c \
  "CREATE DATABASE ${RECOVERY_DB};"
docker exec just4park-recovered-postgres-1 pg_restore -U postgres \
  -d ${RECOVERY_DB} --no-owner --no-privileges \
  /tmp/just4park_backup_20261208.dump
```

### Step 3 — Validate the recovery DB before pointing anything at it

```sh
docker exec just4park-recovered-postgres-1 psql -U postgres -d ${RECOVERY_DB} -c "
  SELECT version_num FROM alembic_version;
  SELECT COUNT(*) FROM occupancy_snapshots;
  SELECT COUNT(*) FROM users;
  SELECT COUNT(*) FROM bookings;
  SELECT COUNT(*) FROM public_lots;
"
```

Expected (pre-migration):
- `alembic_version` = `a4c2e1d8f907`
- `occupancy_snapshots` ≥ 37794 (original rehearsal count; may be higher if the backup is newer)
- `users` ≥ 27, `public_lots` ≥ 145, `bookings` ≥ 2

### Step 4 — Replay post-backup writes into the recovery DB (when needed)

If the live DB has accepted bookings, appeals, or user writes after the backup was taken, reconcile them from `just4park_post_migration_${POST_TS}.dump` before switching. This is an owner decision — call it out as a maintenance-window step. The GIS poller's occupancy snapshots can be re-collected from the municipality on next poll and do **not** need manual replay; user-facing writes (bookings, appeals, users) do.

### Step 5 — Owner authorizes switch

Only the owner cuts over. The services' `DATABASE_URL` changes from `.../just4park` to `.../${RECOVERY_DB}`, services restart. The original `just4park` database **stays untouched** in Postgres as a safety net.

### Step 6 — Retire the original (separate authorization)

Only after the recovery DB has run live for an owner-defined observation window (e.g. 24 hours) with no issue, rename the original: `ALTER DATABASE just4park RENAME TO just4park_pre_rollback_${POST_TS};`. Never `DROP`. Keep every backup until the owner explicitly says to delete it.

### What this procedure does NOT do

- Does not run `DROP DATABASE just4park`.
- Does not rename the active database until the recovery DB is live and validated.
- Does not delete any existing backup.
- Does not require destroying data to roll back.
- Does not pretend an `ALTER TYPE ... ADD VALUE` is reversible without caveats: the `b7c9d1e4f602` downgrade rebuilds the enum through a column rewrite, which takes an `ACCESS EXCLUSIVE` lock on `availability_windows` and fails if any row has `package_type = 'monthly'`. If any monthly listing has been written since the migration, true downgrade is unavailable and the only path back is restore-from-backup (steps 1–6).

### When a maintenance window is needed

- Step 5 (connection switchover) requires brief downtime per service while env is updated and containers restart. Expected under 60 s if images are already warm.
- Step 4 (data reconciliation) is an owner decision and can take longer depending on volume of post-backup writes.

### Rollback rehearsal

The non-destructive restore (steps 1–3) was rehearsed against the isolated `just4park_rehearsal_20261208` DB on 2026-12-08: restore from backup succeeded, counts matched, Alembic revision came back to `a4c2e1d8f907`. The downgrade SQL path (per-migration `downgrade()`) was not rehearsed against populated data for `b7c9d1e4f602` because the destructive enum-rewrite is only safe when no monthly listing exists — the restore-from-backup path (steps 1–6) is preferred in all cases.

## What this request authorizes
- Running the 3 migrations above against the active `just4park` database.
- Does **not** authorize any data write, re-seed, service restart, or activation on `127.0.0.1:5199`.
- Does **not** authorize destroying the backup.

## Required owner response
- **APPROVE** — I apply the migrations and verify counts; re-report.
- **REQUEST CHANGES** — name what to change.
