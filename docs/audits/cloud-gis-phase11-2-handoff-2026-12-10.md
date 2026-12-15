# Phase 11.2 - Cloud GIS Data Stability and Backend Handoff

**Date:** 2026-12-10  
**Workspace:** `/Users/alon/just4park`  
**Branch:** `devloper`  
**Scope:** Read-only production/AWS/database verification, plus a frontend stale-label correction. No RDS, shared Compose, credentials, prediction logic, or collector infrastructure was changed. No service was restarted and no historical data was deleted.

## Production collection

- EventBridge Scheduler group `just4park-gis`, schedule `just4park-gis-every-10min`: `ENABLED`, `rate(10 minutes)`, flexible window `OFF`; target is `just4park-gis-collector`.
- Read all 14 versions of `manifests/gis/latest.json`. Scheduled timestamps ran from `2026-12-10T07:13:11Z` through `2026-12-10T09:23:11Z`; every adjacent gap was exactly 600 seconds. There were 14 unique cycle IDs, no missing scheduled cycle in that interval, and no duplicate cycle ID.
- All 14 manifests report 94 records. The newest cycle `91f543ac-0f47-58a7-aa07-453045d7455b` was fetched at `09:24:02.279830Z`. Its raw and Parquet objects were read by their manifest VersionIds. The raw gzip/JSON contained 94 records and the matching cycle ID; SHA-256 matched the manifest. The Parquet SHA-256 and framing matched, and the running Public Lots container independently parsed the latest Parquet with PyArrow and returned 94 readings.
- For the first 13 production cycles, manifest, raw, and Parquet exact-version reads all passed SHA-256, S3 checksum, VersionId, gzip/JSON record-count, Parquet framing, and cycle-ID checks. The latest 14th cycle passed the same raw and manifest checks; its Parquet was also parsed and row-count checked by the application reader.
- Lambda CloudWatch metrics from 07:13Z through 09:26Z: 18 invocations, zero errors, zero throttles; mean duration by hourly bucket was 1.50s, 1.46s, and 1.78s. Production S3 manifests account for 14 cycles; the other four invocations align with the isolated validation/manual runs recorded in the Phase 11 audit. The validation EventBridge schedule is disabled. Its separate prefix currently contains eight isolated validation cycle sets (24 object versions: raw, Parquet, manifest per cycle); those objects are not counted as production history.
- The local `just4park-gis-poller-1` container is exited, `GIS_LOCAL_INGEST_ENABLED=false`, and the local PostgreSQL snapshot's newest occupancy row remains `2026-12-10T07:05:39.437218Z`. Cloud scheduled collection continued through 09:23Z, independent of the local poller.

## Historical reconciliation and local database

The local Compose PostgreSQL container `just4park-postgres-1` was queried in a read-only transaction. Its complete `occupancy_snapshots` count is still **12,602**: **9,121 legacy rows** (`collection_cycle_id IS NULL`) and **3,481 cycle-keyed rows** in **37 cycles**. Newest `fetched_at` remains `2026-12-10T07:05:39.437218Z`. All 37 `gis_archive_outbox` rows are `archived`; their `record_count` and `snapshot_count` both sum to 3,481.

- The earlier same-day S3 migration audit verified semantic row fingerprints for the 4,421-row and 4,042-row legacy exports (8,463 rows total). This phase compared the remaining 658-row Parquet export against the local PostgreSQL rows across all nine exported columns, including row ID and nullable cycle ID: 658/658 exact row matches, zero mismatches.
- For all 37 cycle-keyed batches, read the exact S3 raw and Parquet VersionIds stored in the local outbox. Each raw gzip payload had the matching cycle ID and record count, and its canonical payload SHA matched the producer's outbox `payload_sha256`. Each Parquet object passed its stored SHA-256 metadata and S3 checksum, the exact VersionId, row count, and cycle-ID checks. Result: 37/37 batches, 3,481/3,481 observations reconciled.
- Combined reconciliation: 4,421 + 4,042 + 658 + 3,481 = **12,602**. No PostgreSQL row or Docker volume was changed.

## Reader freshness, failure handling, and Search V2

Runtime settings read from the running Public Lots container: S3 latest reader enabled; local GIS ingest disabled; cache TTL 30s; bounded stale cache fallback 1,200s; stale threshold 600s; maximum accepted live snapshot age 3,600s. A direct reader call returned 94 records, fetched at `09:24:02.279830Z`; at that read they were about 1.9 minutes old and the maximum provider observation age was about 3.3 minutes.

The provider marks readings stale after 10 minutes and ignores them after 60 minutes. On S3 read failure it may use its in-memory last verified cycle for at most 20 minutes; the original observation timestamp remains attached, so freshness checks still run. Once that fallback expires, the code returns no live S3 reading and uses forecast data only when enabled; otherwise it returns UNKNOWN. Search V2 and prediction request construction carry `is_stale`; ranking marks stale availability as a limitation and does not call stale AVAILABLE readings “currently available.”

The stale warning was present, but the Search V2 recommended card also labeled stale AVAILABLE data “available now.” I corrected that presentation to show an unknown current status while keeping the stale warning and observation time. The active Vite frontend hot-reloaded the change without restart, and port 5199 continued returning HTTP 200. No prediction algorithm changed.

## Outbox archiver and integration handoff

The Public Lots log emits `GIS S3 archive worker unavailable (TimeoutError)` repeatedly (for example, 09:19:55Z, 09:21:11Z, 09:22:29Z, and 09:23:46Z). The log line contains only the wrapper exception type and does not include the underlying database endpoint or driver detail. Public Lots `/health` on port 8002 timed out after five seconds, while the frontend on port 5199 returned HTTP 200. Separately, a direct S3 reader call from the same running container succeeded. All local outbox rows currently read are already archived, so no pending row is waiting for an S3 upload.

**Backend/database handoff:** investigate the running Public Lots database connection/pool and health query, then inspect the underlying timeout before changing shared database configuration. Once database connectivity is healthy, recheck the outbox watermark and Search V2/API end-to-end against the verified latest S3 cycle. Do not restart Public Lots or PostgreSQL while the database engineer is working. This phase made no database or Compose configuration changes.

## Monitoring, storage, and cost

- CloudWatch for the collector over the measured production interval showed zero Lambda errors and zero throttles. The CloudFormation `AlarmEmail` parameter is empty and the alarm SNS topic has zero subscriptions, so email delivery is not configured.
- Prepare email alerting by supplying the owner's address as the stack `AlarmEmail` parameter, applying it through the existing CloudFormation stack, then confirming the SNS subscription and its confirmation state. This was not applied because no owner address was supplied.
- No S3 lifecycle configuration is present. Relevant prefix inventory (all versions, as read during this phase): `raw/gis/` 57 objects / 1,112,917 bytes; `analytics/gis/` 51 / 456,472 bytes; production latest manifest versions 14 / 10,514 bytes; `historical/observations/` 5 / 866,198 bytes. These checked prefixes total 2,446,101 bytes; this is not a whole-bucket total.
- The 14 verified production cycles added 440,560 raw+Parquet bytes plus 10,514 manifest-version bytes, 451,074 bytes total. At 144 cycles/day and this observed batch size, projected growth is about 139 MB per 30 days (about 0.13 GiB), before future source-size changes. Versioning and indefinite retention mean storage continues to accumulate.
- The prior Phase 11 estimate remains about **$0.19/month** for Lambda compute/requests and S3 requests at this volume, excluding CloudWatch logs/metrics, storage, taxes, discounts, and free-tier effects. This is a list-price estimate, not a collector-attributed bill. Cost Explorer had not produced Dec 10 charges in the earlier same-day audit; shared-account historic totals were not attributable to this collector.

## Historical cleanup proposal - not executed

No data cleanup was run. The local snapshot is no longer accumulating because the local poller is stopped and the cloud Lambda writes only to S3.

1. After the database/backend engineer confirms no local consumer needs the legacy snapshot rows, consider exactly **9,121** rows where `collection_cycle_id IS NULL`; the candidate set is bounded by the three verified historical exports (4,421 + 4,042 + 658 rows). Before any later deletion approval, repeat a read-only count and compare row fingerprints to the recorded archive digests.
2. Keep the **3,481** cycle-keyed snapshot rows and **37** archived outbox rows until the engineer confirms how the application uses the outbox and watermark and documents a restore path. Any later cleanup must separately verify each exact S3 VersionId and reconciled count before deleting that candidate set.
3. Do not expire S3 object versions as part of this proposal. Establish a retention period and test restore/rollback first, then request separate authorization for any S3 lifecycle or delete operation.

## Verification run

- `.venv/bin/python -m pytest -q tests/public_lots_service/test_s3_occupancy_reader.py tests/public_lots_service/test_ranking_v2.py`: **24 passed**.
- `npm test -- --run src/components/RecommendedLotCard.test.tsx`: **37 passed**.
- `http://127.0.0.1:5199/`: HTTP 200 after hot reload. `http://127.0.0.1:8002/health`: timed out; see backend handoff.

## Change boundaries

No Lambda, Scheduler, CloudFormation, S3, database, credential, Compose, prediction, or unrelated AWS resource was modified. No restart, merge, or push was performed. The only source edits in this report are the stale-status label fix and its focused regression assertion in the frontend; all other existing checkout changes were preserved.
