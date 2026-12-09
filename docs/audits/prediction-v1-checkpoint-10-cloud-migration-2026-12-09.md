# JUST4PARK Checkpoint 10 — Cloud migration execution report

**Date:** 2026-12-09 (Asia/Jerusalem)  
**Repository:** `/Users/alon/just4park`, branch `devloper`  
**Status:** Historical analytics migration executed and verified. Continuous S3 ingestion and cloud cutover are prepared in source but remain inactive pending database and service activation approvals.

## Executive results

- Uploaded **45 new data objects, 113,918,453 bytes**. All were read back from S3 and compared to local SHA-256. Five other manifest entries were already present at the same checksum. The bucket's final current-object inventory is **52 objects / 115,758,023 bytes** (includes manifests and connectivity-test artifacts; not all are migration payloads). Versioning is enabled, Block Public Access is enabled, and default encryption is SSE-S3 AES256.
- A verified existing V1 model object was read from S3 and restored locally; its SHA-256 is `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`. The model object is 1,745,298 bytes, VersionId `fR2UYOY0dYeQy6iAjP5iUKLPudk.llhH`.
- Historical occupancy observations in the included source extracts span **2026-11-30 09:43:32.637 UTC through 2026-12-09 14:45:50.158132 UTC** and cover **145 parking lots**. The independent occupancy extracts contain 37,794 + 4,421 + 4,042 = 46,257 rows; the 90,334-row CSV export overlaps the first table extract, and the 90,334 eligible-source staging rows are derived from that CSV. The pre-poller extract has 3,869 identities after repeated rows. The migration manifests do not assert a cross-file global deduplicated identity count; **45,723** is the aggregate distinct count from the non-overlapping pre-poller and active-delta periods plus the Dec 8 archive extract as reconciled in the source inventory, not the raw row sum. Source payloads retain repeat observations. Counts and provenance are in the migration manifest; source payloads declare GIS/live provenance that was not independently certified against the upstream provider.
- A consistent local full-database backup was restored and checked in an isolated no-network, no-port PostgreSQL container. It was not uploaded to S3. The database contains sensitive application tables, so whole-database S3 transfer remains outside the analytics authorization.
- No data, database volumes, historical source files, Docker images, or build cache were deleted. No active DB migration, service restart, deployment, branch change, or cloud compute creation occurred.

## Historical migration and inventory

The object keys are checksum-addressed and preserve source artifacts. Duplicate file contents share one S3 object. Upload readback was checked by recomputing SHA-256. S3 inventory was obtained through the full `list_objects_v2` paginator:

| Prefix | Current objects (inventory at 2026-12-09) | Bytes |
|---|---:|---:|
| `context/` | included in total | 2,664,666 |
| `evaluation/` | included in total | 672,988 |
| `forecasts/` | included in total | 56,157,896 |
| `historical/` | included in total | 860,365 |
| `manifests/` | included in total | 94,084 |
| `models/` | included in total | 1,932,391 |
| `processed/` | included in total | 183,339 |
| `raw/` | included in total | 600,842 |
| `reports/` | included in total | 42,568 |
| `training/` | included in total | 52,548,696 |
| All prefixes, including test/connectivity objects | **52 objects** | **115,758,023** |

Counts by migration manifest status: 45 `verified_uploaded`, 5 `verified_existing_same_checksum`, and 4 excluded full-database or uncertain-scope records. The full current object inventory also contains three connectivity/test objects; their presence is recorded and they were not removed. Bucket policy lookup returned `NoSuchBucketPolicy`: although public access is blocked and default encryption/versioning are enabled, an explicit TLS-only bucket policy and least-privilege application identity have not been established. The successful transfer used the existing custom-process credential configuration associated with a broad administrator user. It must not be used as the ongoing production worker identity.

Included artifacts cover historical observation exports, GIS layers and contexts, training/feature data, V3 research and experimental models, forecast grids, evaluation and event/context data, reports, and manifests. Excluded from the analytics transfer: whole database archives (sensitive application records and uncertain scope), appeals documents, credentials, and unrelated personal data. A few local backup-directory artifacts beyond the enumerated manifest were not recursively classified; see remaining inventory limitation below.

## Backup and restore validation

- Active PostgreSQL was read in a repeatable-read snapshot: PostgreSQL 16.16, revision `b7c9d1e4f602`, 145 lots, 8,463 occupancy snapshots. Snapshot bounds were `2026-12-08T22:29:19.998344Z` to `2026-12-09T14:45:50.158132Z`.
- Protected local backup: `/Users/alon/.just4park-backups/active-db-restore-check-20261209T145229Z/just4park-consistent.dump`, 3,735,464 bytes, SHA-256 `8be190c91815838f8f00e32329ddacf932be1219dd4eb737c031ba01fe031d2c`. `pg_restore --list` succeeded (179 TOC entries).
- The exact dump restored successfully in an isolated temporary PostgreSQL container with `--network none`, no published port, and temporary storage. Revision, lot/snapshot counts, distinct lots, and fetched-time bounds matched. The temporary container was removed after verification.
- The protected backup is listed in the cleanup manifest as `PROTECTED`. Do not upload it or remove it without the separate owner approval required for whole-database data.

## Continuous ingestion implementation and activation

Local source includes a transactional GIS archive outbox/watermark migration, collection-cycle IDs, compressed raw JSON and Parquet generation, deterministic cycle keys, checksum/readback validation, retries/backoff, restart recovery, credential-process session isolation, and protected diagnostics. Model startup caching verifies the pinned checksum and uses an atomic local cache. Archive/model flags default to false. The existing collector source retains its 600-second schedule.

This implementation is **not active in the running environment**. Active DB remains at `b7c9d1e4f602`; repository migration head is `f4c2a1d9e870`. The outbox/watermark tables are absent in the active DB. The running public-lots container is older (`ed403fe-dirty`) than the edited working tree. No cycle objects exist in the continuous archive prefix, and no two post-activation cycles were verified. Local PostgreSQL collection continues; pending cloud archival is not yet automatic.

Focused tests previously run for the archive worker, model cache and AWS session: **8 passed**, with FastAPI lifecycle deprecation warnings. These tests validate code paths and fakes, not active S3 cycle reconciliation or live credential rotation. The protected diagnostics route exists in source, but live runtime diagnostics were not verified.

### Activation sequence (approval gates apply)

1. Provision a dedicated least-privilege runtime role/principal for only the required S3 prefixes; add and verify a TLS-only bucket policy. Validate credential-process access/refresh from the service container. Do not use the administrator identity for a worker.
2. Review the entire pending Alembic chain and backup identity, then obtain approval to mutate the active development database. After approval, from this checkout:

   ```sh
   JUST4PARK_DATABASE_CLASS=development uv run alembic upgrade f4c2a1d9e870
   ```

3. Build the candidate from `devloper`; verify Compose project, container labels, ports, and source revision. After separate approval for controlled service replacement, set `S3_DATA_BUCKET=just4park-data-prod`, `S3_ARCHIVE_ENABLED=true`, and `S3_MODEL_STORAGE_ENABLED=true` in the active root Compose environment, then recreate only the public-lots service with its dependencies left running. Do not perform this step until migration review and approval are complete.
4. Call protected `GET /internal/diagnostics/s3`; observe two consecutive 600-second collection cycles, compare outbox completions, S3 object/version checksums, and database observation IDs, then confirm retries/recovery. Do not cut over or disable local collection until reconciliation passes.

No active migration or restart was run. Production prediction gate remains false.

## Model, historical reader and application verification

The V1 S3 object passed a versioned readback and exact SHA check, then was restored to a temporary local path and compared with the source artifact. The application source has optional startup model retrieval/cache code, but the currently running image does not establish that path is enabled or integrated. There is **no S3 historical reader** in the repository, so date/lot/source/quality-filtered S3 queries and AS-OF reads are not implemented. Search V2's route requires authentication; an unauthenticated POST returned 401, so inference with the S3-loaded model was not verified. The frontend returned HTTP 200 at `http://127.0.0.1:5199/`, and public-lots health returned HTTP 200, but browser-based workflow verification was unavailable because no browser surface was exposed. No prediction release gate change was made.

## Cloud collector recommendation and cost estimate

Recommend **EventBridge Scheduler → Lambda → S3** for the current stateless 10-minute GIS fetcher, with deterministic scheduled-cycle keys, reserved/concurrency guard against overlap, retry policy plus DLQ, CloudWatch metrics/alarms, and a task role limited to the archive prefix. Keep the local application reading current occupancy through a controlled S3 sync/read path or maintain the local collector until the cloud reader and cutover are proven. Do not expose PostgreSQL publicly. No AWS infrastructure or billable compute was created.

Estimate for 4,320 scheduled invocations/month (every 10 minutes for 30 days), 512 MB Lambda, and 60 seconds maximum execution: 129,600 GB-seconds/month. At the standard listed Lambda rate this is about **$2.16/month compute plus $0.000864 requests before free tier**; usage is below the stated 400,000 GB-second and 1 million request monthly free allowances when eligible. Scheduler invocations are below the 14 million monthly free allowance. S3's current 115,758,023 bytes are about 0.108 GiB, approximately **$0.0025/month** at $0.023/GB-month Standard storage. Logs, alarms, requests, transfer, taxes, and account-specific free-tier status are additional/variable.

A minimum 1-minute Fargate task every 10 minutes is approximately 72 billed task-hours/month at 0.25 vCPU/0.5 GB; using the referenced N. Virginia Linux rates, roughly **$0.89/month compute** before logs/network/startup overhead. Lambda is simpler and lower operational burden for short public GIS fetches. If runtime exceeds Lambda limits or requires native long-running dependencies, revisit Fargate. This is an estimate only; validate current regional pricing and workload duration before approval.

## Local storage and cleanup

The cleanup manifest records verified archived source candidates, active files, protected database dumps, caches, and restore instructions. It includes the new protected restore-check dump. S3 readback supports the archive classifications, but **no cleanup has been performed**. The enumerated verified archived local source bytes are approximately **67,166,993 bytes (about 64 MiB)** as recorded in the manifest; this is a conservative source-file estimate, not the disk recovery realized. Re-check active dependencies and obtain approval for the exact paths before deletion.

Largest observed local/cache footprints included `.mypy_cache` about 222 MiB, `.venv` about 686 MiB, `frontend/node_modules` about 163 MiB, and Docker build cache 24.71 GB with 13.69 GB reported reclaimable. Python/frontend caches and Docker build cache are reproducible but not automatically eligible for removal; no prune command ran. Docker images/volumes were preserved. Host free disk was about 9.9 GiB at initial inventory and can vary.

## Blockers and evidence limits

1. Active Alembic chain is unapplied and requires explicit active DB migration approval; service replacement likewise requires approval.
2. The runtime S3 principal is not least privilege, and no TLS-only bucket policy exists.
3. No post-activation archive cycles, failure-recovery cycles, or two-cycle count reconciliation have occurred.
4. Historical S3 query reader and AS-OF semantics are absent.
5. Model startup integration is not active in the running image; authenticated Search V2 inference with that model is unverified.
6. No AWS scheduler/Lambda/IaC deployment or collector cutover was performed. Keep only one collector active during any future cutover.
7. Whole-database S3 transfer requires separate explicit owner approval; full database contains sensitive application scope. Local backup/restore succeeded, S3 backup did not occur.
8. Source provenance is based on local manifests and source records; upstream GIS payload authenticity was not independently attested. The inventory covers identified project datasets and backup artifacts, not an unrestricted scan of personal directories.
9. Interactive browser verification was unavailable; only local HTTP health/page checks succeeded.

## Deliverables

- [S3 migration manifest](s3-data-migration-manifest.csv): source path, size, SHA-256, record count or explicit non-tabular designation, time range, lot count, provenance, quality, key/version, status, and cleanup note.
- [Local storage cleanup manifest](local-storage-cleanup-manifest.csv): exact path, bytes, classification, S3 key/version/checksum where applicable, restore instructions, estimated reclaimable bytes, and eligibility. No deletion is authorized by this report.

## Continuous-ingestion follow-up — live verification

A live follow-up found the local GIS poller continuing on a nominal 600-second cadence, with a 14:25 UTC read timeout followed by successful ingests at 14:35:48, 14:45:50, and 14:55:52 UTC. PostgreSQL recorded 94 live observations per successful cycle. The active DB is now at 8,557 rows, 8,005 distinct `(lot_id, observed_at, source)` identities, 145 lots, latest fetched at `2026-12-09T14:55:51.748243Z`. Alembic remains `b7c9d1e4f602`; archive outbox and watermark tables remain absent.

Live paginated S3 listing returned zero objects under both `analytics/gis/` and `raw/gis/year=`. The six current objects under `raw/gis/` are checksum-addressed historical migration artifacts; the latest was `current_occupancy_context.csv` last modified `2026-12-09T14:33:46Z`. No collection-cycle S3 object was found. Continuous-cycle archive count is therefore zero and cannot reconcile to the current PostgreSQL observations. No second collector or artificial ingest was started.

The host 5-minute `com.just4park.routing-credentials` LaunchAgent reported 66 runs and last exit code 0; its log records repeated refreshed credential expirations. The S3 prefix query using the mounted custom-process profile succeeded. This confirms host refresh and current custom-process access, not automatic refresh exercised by the older running public-lots image.

An opt-in `compose.s3-archive-activation.yml` overlay and [activation review](continuous-s3-ingestion-activation-review-2026-12-09.md) were prepared and rendered with `docker compose config`; the overlay is not in the active `COMPOSE_FILE`. The running poller/service image revision remains `ed403fe-dirty`, while the current checkout contains the cycle-ID and transactional outbox implementation. Active database migration and replacement of the two existing service containers remain owner-approval gates. The activation review records exact commands and the two-cycle post-activation evidence checklist. No active service, database, local observation, or S3 object was changed in this follow-up.


## Authorized local archive cleanup — executed

**Completed:** 2026-12-09, after the owner explicitly authorized removal of verified redundant local parking analytics files. The exact unlink timestamp was not captured; all removals completed before the next observed live GIS commit at `2026-12-09T15:05:53.478408Z`.

- Removed **30 exact local files** totaling **67,166,993 logical bytes** (64.05 MiB). Their pre-delete allocated block total was 67,219,456 bytes. Every file had a matching migration-manifest record, was a regular non-symlink, was outside Git, was not open by a process, was not mounted in a running container, and passed a fresh local SHA-256 check. Each corresponding exact S3 VersionId was read back and matched the local byte count and SHA-256. All 30 exact versions were then restored to temporary storage in the running container, checked byte-for-byte by size and SHA-256, and that temporary restore directory was removed.
- `df -k /Users/alon/just4park` available blocks increased from **7,954,348 KiB** immediately before unlink to **8,025,248 KiB** after restoration validation and temp removal: **70,900 KiB / 69.24 MiB** observed additional free space. Report the measured filesystem delta rather than assuming it equals logical file sizes.
- Retained all Git-tracked files, app source, active V1 model/cache, all database dumps, and Docker data. No container, volume, service, local poller, or Docker cache was stopped, pruned, or removed. Cleanup manifest now records every removed path, S3 key/version, hash, logical/allocated bytes, and restore verification.
- After cleanup: frontend HTTP **200** at port 5199; public-lots health HTTP **200** with `db=up`; Postgres `pg_isready` accepted connections. The sole root Compose GIS poller remained up and logged a successful cycle at `2026-12-09T15:05:54.247531Z`, committing 94 snapshots. Current occupancy table then contained 8,651 rows, 8,099 distinct `(lot_id, observed_at, source)` identities, and 145 lots. Cleanup did not modify Search V2, prediction code/model, AWS routing, or production prediction gate. An authenticated Search V2 journey and an actual AWS ETA request were not performed as part of file cleanup.

Exact deleted local paths:
- `/Users/alon/.just4park-backups/occupancy_live.csv.gz`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-02-staging/eligible_source_rows.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/gis_layer_410_retrieval_20261209.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/gis_layer_852_retrieval_20261209.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/gis_layer_853_retrieval_20261209.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/gis_layer_970_retrieval_20261209.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/gis_layer_970_checkpoint04.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/current_lots.tsv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/event_source_registry.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/event_to_parking_associations.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/municipal_road_disruptions_next48h.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/transition_research.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/experimental_forecast_48h.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/prediction_v3_consolidated_analysis.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/prediction_v3_consolidated_manifest.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/prediction_v3_distribution_report.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/consolidated-v2/prediction_v3_consolidated_analysis.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/consolidated-v2/prediction_v3_consolidated_manifest.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/consolidated-v2/prediction_v3_distribution_report.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/current_occupancy_context.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/experimental-v3/experimental_forecast_48h_checkpoint04.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/experimental-v3/experimental_forecast_48h_checkpoint04.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/experimental-v3/prediction-v3-exp-10m-f7dd24490bff.pkl`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/experimental-v3/prediction-v3-exp-30m-f7dd24490bff.pkl`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/experimental-v3/prediction-v3-exp-60m-f7dd24490bff.pkl`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/prospective_event_study_plan_checkpoint04.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/selected_lot_forecast_checkpoint04.csv`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/selected_lot_forecast_checkpoint04.svg`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/tournament_checkpoint04.json`
- `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/transition_research_checkpoint04.csv`
