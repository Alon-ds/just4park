# Follow-up status

This audit records the earlier pre-deployment snapshot. The collector has since been deployed and validated; see [Cloud GIS Collector Phase 11 execution audit](cloud-gis-collector-phase11-2026-12-10.md) for the current AWS schedule, S3 verification, local cutover, and remaining live Search V2 limitation.

# S3-first parking observation migration audit — 2026-12-10

## Scope and safety

- Repository: `/Users/alon/just4park`, branch `devloper`; no branch change or push.
- The working tree contains active Marketplace, frontend and Appeals edits. Those files were not changed. Issue #59 is open; its latest checkpoint comments cover other work, so this audit is recorded in a new audit file without altering those workstreams.
- No Docker volume, PostgreSQL row, local archive, branch or unrelated AWS resource was deleted. No AWS Lambda, Scheduler, or cloud collector was provisioned or enabled.
- Contrary to the supplied status, `just4park-gis-poller-1` is running (`unless-stopped`), started `2026-12-09T17:10:21Z`, interval 600 seconds, posting to the local public-lots API on port 8002. This inspection did not start, stop or restart it. It has generated cycle-ID observations and S3 archive objects; local-only collection is not yet cut over.

## Active PostgreSQL state

Read-only query of the active `just4park` database at final audit check (2026-12-10 04:43 UTC):

- `occupancy_snapshots`: 11,380 rows total.
- Legacy rows (`collection_cycle_id IS NULL`): 9,121.
- Cycle-keyed rows: 2,259 across 24 outbox cycles; all 24 outbox rows say `archived` (0 pending, 0 failed).
- Legacy `source=live`: 9,121 rows, 8,477 distinct `(lot_id, observed_at, source)` identities, 145 lots. Statuses: 5,168 known/non-UNKNOWN and 3,953 UNKNOWN.
- The legacy rows span `2026-12-08T22:29:19.998344Z` through `2026-12-09T16:06:15.392347Z` by fetched_at.

The supplied figure of 10,907 is stale. The current total grew as the already-running local poller continued collection; no rows were deleted. At final check, four latest consecutive 10-minute local cycles were verified against their exact S3 object versions:

| Cycle ID | Scheduled UTC | Fetched UTC | PostgreSQL and raw S3 records | Raw S3 key / VersionId | Raw SHA-256 | Parquet S3 key / VersionId | Parquet SHA-256 |
|---|---|---|---:|---|---|---|---|
| `226e5021-a19e-4b3d-8cb6-c5aa9d52b98c` | 04:15:38.109632 | 04:15:39.363938 | 94 | `raw/gis/year=2026/month=12/day=10/collection_cycle_id=226e5021-a19e-4b3d-8cb6-c5aa9d52b98c.json.gz` / `xInd7JOgvbvgvaYfH3IwveC3sd7vwe2F` | `d056412e46de8a15ca57214c56eb0c6bb6ec345afb3de71876242f161fe45717` | `analytics/gis/year=2026/month=12/day=10/collection_cycle_id=226e5021-a19e-4b3d-8cb6-c5aa9d52b98c.parquet` / `1TRzVQml8FWrTP_0AvXF6GwwYA4k0nx2` | `0c93ba5472dfc34b208bd6e0ed1205f4f674045836f7ede3927d9eb20114713e` |
| `3ff5e6b4-dffc-4602-a661-1582864bc49d` | 04:25:38.279387 | 04:25:41.078981 | 97 | `raw/gis/year=2026/month=12/day=10/collection_cycle_id=3ff5e6b4-dffc-4602-a661-1582864bc49d.json.gz` / `mE.1zgq10ECHtQzO.PvGG0XcwrhKC8uX` | `e4e7ebd9ed62f43c680018fa01a000224b061fe71d231cf120bdd6b54694ec19` | `analytics/gis/year=2026/month=12/day=10/collection_cycle_id=3ff5e6b4-dffc-4602-a661-1582864bc49d.parquet` / `ZdHksX2ojCiIM6dTKod1_3uNS6oxgs.l` | `2e83a73339d071e3845d908a5ef5be4223956c4654e8bc15fef36e3a6952dae4` |
| `57e2dca9-381d-4aff-9f81-b7e6a5c61a08` | 04:35:38.197160 | 04:35:39.721568 | 94 | `raw/gis/year=2026/month=12/day=10/collection_cycle_id=57e2dca9-381d-4aff-9f81-b7e6a5c61a08.json.gz` / `TWFie29JXYXHBNfP5YGUDj8sXYzzYey7` | `ac4ec7ef5a1358ececcb9a4490fc6e883ced0517e071c8280f17ebf35ec10922` | `analytics/gis/year=2026/month=12/day=10/collection_cycle_id=57e2dca9-381d-4aff-9f81-b7e6a5c61a08.parquet` / `AvoRSxf5IRX01ye9MZWTsRk0A4_c0gl8` | `5a8911b2436a71f26a66b51c42e045733bfddae65cd7648c0775b13c6ebac92f` |
| `8f14b225-2e15-4750-a788-283e2a2acf2d` | 04:45:38.159501 | 04:45:40.423825 | 94 | `raw/gis/year=2026/month=12/day=10/collection_cycle_id=8f14b225-2e15-4750-a788-283e2a2acf2d.json.gz` / `g7D.gM0fVfxBwAB1wl1Wb84b8dx791Xu` | `6ffb5c84d98f831fb2c9b5ff2c10c5570bb0a08c5c3bdd7ec4f39039fde452f1` | `analytics/gis/year=2026/month=12/day=10/collection_cycle_id=8f14b225-2e15-4750-a788-283e2a2acf2d.parquet` / `.vKCOg3kqU3RNF.6gvRFKYF5pdJ4lvAL` | `a27f54c79e20258c825edf1dfb2f7c70f86a79cb9fa072c89d57ca571044af5c` |

For all eight exact S3 versions, actual bytes were downloaded and SHA-256 matched both the object's `sha256` metadata and S3's returned SHA-256 checksum. Each raw object decompressed, carried the matching cycle ID and had exactly the outbox's record count; each Parquet object had valid `PAR1` framing. These are real archived cycles from the **local** poller, not the new cloud Lambda.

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
- The outbox row and JSON payload are currently retained after archive, so metadata/payload grows with every cycle. No bounded compaction is active. At final check there were 24 rows with status `archived`.
- `forecast_training.py` reads up to 90 days of PostgreSQL snapshots and updates derived `LotStat`; `prune_old_snapshots()` deletes beyond 90 days and `scripts/prune_occupancy_snapshots.py` plus a systemd timer exist. This is not an S3-verified deletion path and must not be used for production retention. There is no verified S3 historical reader wired to training research.
- Search occupancy reads the latest `OccupancySnapshot` from local PostgreSQL. Prediction shadow worker reads current occupancy from that table; migration must preserve its latest-state contract. No active model, weights, routing or Appeals code changed.
- Exact code/test ownership for new storage-retention or prediction-history reader work is not explicitly assigned in the latest Issue #59 checkpoint. Existing uncommitted Marketplace/Appeals/frontend work was preserved. The next backend storage change should be scoped to new files plus an isolated test database, then coordinated with the prediction/data owner before changing their readers.

## Approval checkpoint

## Cloud collector implementation prepared, not deployed

- Added `lambda/gis_collector/handler.py`: independent layer-970 GIS fetch directly from the municipal endpoint; deterministic UUID5 cycle ID from source and UTC scheduled time; raw gzip JSON plus normalized Zstandard Parquet; observed/fetched/scheduled timestamps; invalid or stale occupancy remains `UNKNOWN`; S3 conditional writes, version/checksum/read-back verification and retry resume when only the raw object exists. The handler does not call the local API, Docker or PostgreSQL.
- Added `infra/aws/just4park-gis-cloud-collector.yaml`: dedicated execution and Scheduler roles, 14-day log group, retained SQS DLQ, alarms, SNS email subscription parameter, 600-second EventBridge Scheduler with flexible window off and `ScheduleState=DISABLED` by default, reserved concurrency 1. The execution role has only `GetObject`/`PutObject` on `raw/gis/*` and `analytics/gis/*`, namespace-constrained CloudWatch metrics, exact log group, and this collector's DLQ; it has no delete permission, no backup-bucket access, and uses temporary Lambda role credentials. The schedule is placed in a dedicated tagged schedule group.
- Pinned direct and transitive Python dependencies in `lambda/gis_collector/requirements.lock`; packaging requires hashes. Built the x86_64 Python 3.12 deployment ZIP locally at `/tmp/j4p-gis-final.OfuXSq/gis-collector.zip` (80 MB ZIP; SHA-256 `62cdad71eb76225f4c92449eeeb8519f6a760c32a6ed0905ddc34dbcc7920128`). ZIP integrity passed. It was not uploaded or deployed.
- Five isolated handler tests pass, including three consecutive simulated 10-minute schedule instants and duplicate retries (6 unique objects for 3 cycles), a temporary Parquet-write failure resumed from raw S3, deterministic cycle IDs, normalized status and SHA-256 checks. These are mock-S3 tests, not live cloud collection cycles.
- CloudFormation `cfn-lint` for `us-east-1` passes with no findings. No stack was deployed, no paid compute provisioned, no EventBridge schedule enabled, no Lambda invoked, and no additional AWS object was written for these tests.

## Not yet S3-authoritative at runtime

This work does not yet switch website/Search V2 or prediction/research reads from PostgreSQL to S3, does not compact the PostgreSQL archive outbox, and does not implement S3-verified historical retention. Search and prediction currently rely on current PostgreSQL occupancy; the local poller still writes every ten minutes. All 11,001 PostgreSQL observations remain intact. This preserves existing behavior while the cloud collector is prepared, but means the owner's cloud-only objective is not yet live.

## Explicit approval checkpoint

The non-destructive audit, exact reconciliation, missing 658-row S3 archive, collector implementation, package and IaC validation are complete. The next production cutover still requires the owner's explicit go-ahead because the current instruction says to stop before production activation or historical deletion. The cutover will need to deploy the stack with schedule disabled; verify temporary role credentials, S3 write/read-back and failure recovery; validate three scheduled cloud cycles; switch current occupancy reads while preserving the prediction algorithm/model; then stop the existing local poller and enable the AWS schedule, maintaining exactly one collector. Historical PostgreSQL rows/outbox will remain until an S3 historical reader, retention design, restore proof and separate deletion approval are in place.

At final check the local poller was still running (`running`, restart policy `unless-stopped`); local PostgreSQL stored 11,380 observations; no cloud collector or S3-authoritative prediction reader was active; and no local history had been deleted.
