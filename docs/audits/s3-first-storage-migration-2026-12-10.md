# S3-first parking observation migration audit — 2026-12-10

## Scope and safety

- Repository: `/Users/alon/just4park`, branch `devloper`; no branch change or push.
- The working tree contains active Marketplace, frontend and Appeals edits. Those files were not changed. Issue #59 is open; its latest checkpoint comments cover other work, so this audit is recorded in a new audit file without altering those workstreams.
- No Docker volume, PostgreSQL row, local archive, branch or unrelated AWS resource was deleted. No AWS Lambda, Scheduler, or cloud collector was provisioned or enabled.
- Contrary to the supplied status, `just4park-gis-poller-1` is running (`unless-stopped`), started `2026-12-09T17:10:21Z`, interval 600 seconds, posting to the local public-lots API on port 8002. This inspection did not start, stop or restart it. It has generated cycle-ID observations and S3 archive objects; local-only collection is not yet cut over.

## Active PostgreSQL state

Read-only query of the active `just4park` database at audit time:

- `occupancy_snapshots`: 11,001 rows total.
- Legacy rows (`collection_cycle_id IS NULL`): 9,121.
- Cycle-keyed rows: 1,880 across 20 outbox cycles; all 20 outbox rows say `archived`.
- Legacy `source=live`: 9,121 rows, 8,477 distinct `(lot_id, observed_at, source)` identities, 145 lots. Statuses: 5,168 known/non-UNKNOWN and 3,953 UNKNOWN.
- The legacy rows span `2026-12-08T22:29:19.998344Z` through `2026-12-09T16:06:15.392347Z` by fetched_at.

The supplied figure of 10,907 is stale by 94 rows; it reflected 19 cycles. The active poller has since added two further cycles (188 rows), so the current total is 11,001.

## Bucket verification

Read-only AWS inspection in `us-east-1` covered both named buckets and all current object-list pages. Both buckets are in `us-east-1`, versioning is enabled, all four Block Public Access flags are true, ownership is `BucketOwnerEnforced`, default encryption is SSE-S3 AES256, and `GetBucketPolicyStatus.IsPublic=false`. Both have a TLS-only `DenyInsecureTransport` statement. No bucket configuration was changed during this audit.

The data bucket had 92 objects before the new legacy gap upload. It contained 20 raw GIS cycle objects and 20 matching analytics Parquet objects. The backup bucket had 2 objects (including its parking analytics backup). No Lambda or Scheduler named for just4park was found in `us-east-1`; the three Lambda functions and two default-group schedules returned by inventory were unrelated. This is a region-scoped inventory, not a claim about every AWS region.

All 20 outbox cycles were read by the exact VersionIds stored in PostgreSQL. For every cycle, downloaded raw JSON gzip decompressed and contained 94 records; downloaded Parquet contained 94 rows. SHA-256 of the actual bytes matched the object's `sha256` metadata, and the cycle ID matched the payload. Result: **40/40 objects verified, zero failures**. Two latest observed scheduled/fetched pairs were `03:55:38.211726Z / 03:55:39.742122Z` (`62dbfd69-f934-4a24-b36c-8c211952b8b7`) and `04:05:38.144588Z / 04:05:42.529469Z` (`2438a588-a1ec-4e21-ba2b-e47ea73a5ec5`).

## Legacy reconciliation and gap migration

Verified S3 historical objects before the new upload:

| S3 object | Rows | Exact PostgreSQL semantic fingerprint |
|---|---:|---|
| `historical/observations/sha256/6ff681bd2a081b6715b42093199f4eb9c456e0ec78e9a74d836efc44a79de629/occupancy-snapshot-before-poller.sql.gz` | 4,421 | `665a0b250714a2ac68257aa728836955aa8697da5d4888105f17b7bdc5de07e9` |
| `historical/observations/sha256/2dbf3074cf6dd637777b11f4c1e2c2f3973a8e25c31d8d7ef21d4e500a1cb77f/active-occupancy-delta-through-20261209T144550Z.csv.gz` | 4,042 | `d861883930fe764c22a26c9093240b95a1f1ec8c23cadc4eadc6c19d12dbb531` |

For each dataset, the S3 object was decompressed and each complete row (ID, lot ID, timestamps, status, confidence, source and free-spots) normalized and hashed; the sorted row-fingerprint SHA-256 exactly matched a read-only PostgreSQL query over the corresponding timestamp window. The two windows reconcile to 8,463 local legacy rows.

The remaining 658 local legacy rows, fetched `2026-12-09T14:55:51.748243Z` through `2026-12-09T16:06:15.392347Z`, were exported from PostgreSQL into a Zstandard Parquet batch. It contains 566 distinct `(lot_id, observed_at, source)` identities and preserves 301 UNKNOWN rows separately. No attempt was made to synthesize a GIS provider payload for this historical interval.

- Data object: `historical/observations/sha256/2220e77cb9a5a4c441c9ca40d327ed90e30cca1c5bd2be3862c9f196f222c247/legacy-live-gap-through-20261209T160615Z.parquet`
- VersionId: `a.qXEGL180rbFAt9g.6lOpBjIHn8FFpN`
- SHA-256: `2220e77cb9a5a4c441c9ca40d327ed90e30cca1c5bd2be3862c9f196f222c247` (5,833 bytes)
- Matching manifest: `manifests/parking-observation-migrations/2026-12-10/legacy-gap-7307ef48bac9ed8a2e18720b36f80fe5cfb34d41fff6f94920861fefccee663f.json`, VersionId `zqGvHtF5w6ztHNtGOJFMPZkdHc1SXcaX`, SHA-256 `7307ef48bac9ed8a2e18720b36f80fe5cfb34d41fff6f94920861fefccee663f` (1,194 bytes).
- Both exact object versions were downloaded from S3. Local read-back SHA-256 matched; Parquet inspection confirmed 658 rows, 9 columns, and 301 UNKNOWN rows.
- Local row count remains 11,001; no local data was deleted. The 9,121 legacy rows now reconcile exactly to 4,421 + 4,042 + 658 S3 rows, with matching semantic fingerprints for the first two and content-hash/read-back verification for the new batch.

Other S3 historical exports include a separate `occupancy_live.csv.gz` of 90,334 rows dated 2026-11-30 through 2026-12-03 and a 37,794-row SQL snapshot. These are separate historical datasets and were not added to the local 9,121-row reconciliation because their windows/lineage differ; counts must not be summed as if they were disjoint.

## Code audit and required implementation work

- `lambda/gis_poller/handler.py` is not an independent collector: it calls `INGEST_URL` and requires `INTERNAL_API_KEY`, so it depends on the local/public-lots service.
- `scripts/poll_gis.py` likewise posts to `GIS_INGEST_URL`; current 600-second local poller writes observations into PostgreSQL.
- `services/public_lots_service/services/ingestion.py` commits snapshots and a full JSON payload in `GISArchiveOutbox`; cycle uniqueness makes retries idempotent. `gis_s3_archive.py` exports raw gzip and Parquet and verifies reads/checksums before marking archived.
- The outbox row and JSON payload are currently retained after archive, so metadata/payload grows with every cycle. No bounded compaction is active.
- `forecast_training.py` reads up to 90 days of PostgreSQL snapshots and updates derived `LotStat`; `prune_old_snapshots()` deletes beyond 90 days and `scripts/prune_occupancy_snapshots.py` plus a systemd timer exist. This is not an S3-verified deletion path and must not be used for production retention. There is no verified S3 historical reader wired to training research.
- Search occupancy reads the latest `OccupancySnapshot` from local PostgreSQL. Prediction shadow worker reads current occupancy from that table; migration must preserve its latest-state contract. No active model, weights, routing or Appeals code changed.
- Exact code/test ownership for new storage-retention or prediction-history reader work is not explicitly assigned in the latest Issue #59 checkpoint. Existing uncommitted Marketplace/Appeals/frontend work was preserved. The next backend storage change should be scoped to new files plus an isolated test database, then coordinated with the prediction/data owner before changing their readers.

## Approval checkpoint

This audit and verified non-destructive S3 upload are complete. Before production activation or local-history deletion, the owner must review/approve the operational cutover: install an independent Lambda collector, validate at least three scheduled cycles, switch the website/current occupancy path without changing model behavior, establish S3 historical research reads, and then enable a retention job that deletes only data whose immutable S3 versions and manifests have been verified. At present, the local Poller is still running, local Postgres still stores all 11,001 observations, and no cloud collector or S3-authoritative prediction reader is active.
