# JUST4PARK Prediction V1 — Checkpoint 09B

**Date:** 2026-12-09 (Asia/Jerusalem)  
**Status:** BLOCKED before backup creation and restore. No active DB migration, backend/poller replacement, deployment, or shadow activation was performed.

## Workspace and runtime

- Checkout `/Users/alon/just4park`, branch `devloper`, HEAD `a1dd9f2c4e5de8f150db7d8bcdf67762fed0a5b8`; clean working tree when inspected. Branch is ahead 1 of `origin/devloper`. No branch switch, commit, or discard.
- Compose project `just4park`, root checkout. Active PostgreSQL container `just4park-postgres-1`, service `postgres`, published only at `127.0.0.1:5433`. Active GIS poller is `just4park-gis-poller-1`; it was not stopped or restarted.
- Read-only DB identity: database `just4park`, PostgreSQL 16.16, Alembic revision `b7c9d1e4f602`. Latest counts: 145 public lots and 7,899 occupancy snapshots. `fetched_at` range: `2026-12-08 22:29:19.998344+00` to `2026-12-09 13:45:06.351303+00`. Extensions: `btree_gist` 1.7, `plpgsql` 1.0, `vector` 0.8.7.
- Host storage check showed 12 GB available on the 228 GB system volume (94% used). PostgreSQL container reports 164 GB available within its data filesystem; this is not evidence of a separately authorized host backup destination.

## Backup and restore

- No new backup was created. No restore or migration rehearsal was run in this checkpoint. I stopped before writes after finding only 12 GB free on the host system volume; the backup directory is on that volume and no separate destination with adequate capacity was verified. This avoids consuming more space needed by the host and active services.
- Existing candidate `/Users/alon/.just4park-backups/just4park-pre-appeals-runtime-migration-20261209T133810Z.dump` is 3,710,525 bytes, mode `600`, SHA-256 `1e5a0d221bc5e1b94904dd6d2786feb5bfd83d986bbf3413aa337100b7980913`. Its provenance, source snapshot counts, Alembic revision, and restore validity have not been established here. The host lacks `pg_restore`; attempts to inspect it through stdin failed because this pg_restore invocation requires a file path. The file was not modified or overwritten, and it is not accepted as the verified backup for Gate A.
- Prior historical `.sql.gz` dumps remain unsuitable as active DB backups (see Checkpoint 09). No credentials were emitted.

## Candidate images, model, collector, event study

- The previous backend candidate was built from `40b43fb-dirty`, not current HEAD. No new candidate image was built or tested against a restored/migrated DB in this checkpoint; image provenance and HTTP inference therefore remain unverified.
- The active GIS poller remains the old image and does not send collection-cycle IDs, as recorded in Checkpoint 09. No candidate poller build or integration test was completed here; no competing collector was started.
- Existing V1 artifact/model is preserved; production release gate remains false. Prior verified report data: artifact SHA-256 `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`, 11,277 training observations and 54 lots. No retraining or model change was made.
- Prospective event-study plan remains preserved with checksum `5f07e83a57e2dd6bada5da98f67231b7265c8006af9387d4a4be0e4bd068b97f`; outcomes remain immature. No event penalty was introduced. See Checkpoint 09 for schedule and exposure caveats.

## Gate A package

Gate A is **not ready**. Verified current DB revision is `b7c9d1e4f602`; intended graph head is `a7b8c9d0e1f2` via `c5d6e7f8a901`, `d6e7f8a901b2`, then `a7b8c9d0e1f2`. The exact proposed command remains `JUST4PARK_DATABASE_CLASS=development uv run alembic upgrade a7b8c9d0e1f2`, but it was not run. The prior Checkpoint 09 isolated rehearsals did not restore a verified backup of this active DB, so they do not satisfy this checkpoint’s Gate A prerequisites. Active backend and GIS poller compatibility must be checked against the exact restored/migrated schema; current poller lacks cycle identity. No active migration is requested or authorized by this report.

**Required next step:** provide or authorize a separate backup/restore destination with adequate verified free capacity. Then verify the existing dump’s provenance/readability or create a fresh consistent custom-format backup, restore it into isolated disposable PostgreSQL, compare counts/ranges/schema, and rehearse the exact migration graph. Keep active services running.

## PRED status snapshot

| IDs | State at Checkpoint 09B |
|---|---|
| PRED-001–006 | Prior model/data pipeline and artifact preserved; no retraining. Historical research evidence remains as documented in Checkpoints 08–09. |
| PRED-007–009 | Candidate backend provenance mismatch unresolved; no current-HEAD candidate inference run. |
| PRED-010–012 | Active poller lacks cycle ID; candidate poller validation and dedup integration matrix not completed. |
| PRED-013–015 | Active DB remains at `b7c9d1e4f602`; backup/restore and exact-path rehearsal blocked; no active migration. |
| PRED-016 | Event study frozen and preserved; outcomes immature. |
| PRED-017 | Production release gate false; shadow persistence and activation remain disabled. |

## Verification and limits

- Read-only inspection confirmed active Compose identity, ports, DB identity/revision, table counts, timestamp bounds, extension versions, and available host disk space.
- No new test suite was run because the isolated restored target required by this checkpoint could not be established safely. Focused test evidence from Checkpoint 09 remains in that report and is not presented as 09B restore/integration evidence.
- No active service was restarted; no active data was deleted or changed; no backup file was overwritten.
