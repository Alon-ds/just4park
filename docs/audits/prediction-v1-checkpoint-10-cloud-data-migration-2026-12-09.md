# JUST4PARK — Cloud Data Migration Checkpoint 10

**Date:** 2026-12-09 (Asia/Jerusalem)  
**Status:** Historical migration and continuous ingestion are blocked before S3 writes. No data objects were uploaded, no IAM or bucket settings were changed, and no active service or database was modified.

## Workspace integrity

- Repository: `/Users/alon/just4park`; branch `devloper`; HEAD matched `origin/devloper` at inspection.
- Preserved concurrent changes in tariff files and the uncommitted Checkpoint 09C backup helper and tests. This checkpoint is a new file; no existing user changes were overwritten.
- Read repository `AGENTS.md` and Checkpoints 09, 09B, and 09C, plus the December 8 historical data inventory.
- No branch switch, worktree creation, service restart, database migration, commit, or deployment occurred.

## Historical data inventory evidence

The latest complete row-level inventory available in this checkout is `docs/audits/prediction-data-inventory-2026-12-08.md`. Its verified file findings are:

| Source | Bytes | Rows / identities | Date range (UTC) | Classification |
|---|---:|---:|---|---|
| `/Users/alon/backups/just4park/just4park_backup_20261208.dump` | 4,095,897 | 37,794 rows; 35,862 observation identities; 145 lots | observed 2026-11-30 09:43:32.637–2026-12-08 07:25:45.195977 | Archived PostgreSQL custom dump; declared live GIS source, but raw-provider provenance not independently retained |
| `/Users/alon/.just4park-backups/occupancy_live.csv.gz` | 534,723 compressed; 9,789,471 uncompressed | 90,334 rows; 21,426 identities; 94 lots | observed 2026-11-30 09:43:32.637–2026-12-03 13:39:29.992094 | Manifest declares real GIS; substantial repeated rows |
| `/Users/alon/.just4park-backups/just4park_20261206T220203Z.sql.gz` | 157,282 | 20,304 rows; 19,476 identities; 94 lots | 2026-11-30 09:43:32.637–2026-12-03 13:39:29.992094 | Historical DB dump; exact occupancy-row duplicate of next SQL dump and subset of Dec 8 dump |
| `/Users/alon/.just4park-backups/just4park_20261206T223020Z.sql.gz` | 157,405 | 20,304 rows; 19,476 identities; 94 lots | 2026-11-30 09:43:32.637–2026-12-03 13:39:29.992094 | Historical DB dump; exact occupancy-row duplicate of prior SQL dump and subset of Dec 8 dump |

Under the inventory's explicit identity rule `(lot_id, observed_at, source, status)`, the Dec 8 dump and CSV together contain 37,812 distinct identities. The SQL dumps are redundant occupancy copies, but originals must be preserved as separate archived sources if migrated. The reports do not establish complete historical coverage. The December 8 inventory records source checksums: custom dump `fd2929962f50a4ef99678eac4d612c336dfe30d6fd2cb71997fee0f7d34d48af`; CSV `58ea2eaa190002b9fcea9c5e05d0464d486584af5fad3424bd7d46da483c7c8d`; SQL dumps `25351a6d2b59281d115bf3c595329f820e446bfa7edafb0c1db050594f56bbee` and `9a3ac434ef0535d76eb75f8a82c87c2c153ed336c0047f9a05cbe94ee6435496`. The archived manifest checksums match these files.

Protected research staging also exists under `~/.just4park-backups/prediction-v3-checkpoint-*`, including forecast grids, GIS retrieval JSON, road-disruption data, event-study artifacts, consolidated analyses, and experimental model pickles. Its full recursive inventory, counts, provenance review, and checksums have not been reconciled in this checkpoint. It is not included in the authorized upload set yet. No synthetic benchmark fixtures or user/appeals records were selected for upload.

The active Compose database measured 7,899 occupancy snapshots on December 9, but checkpoint 09C reports it is at Alembic revision `b7c9d1e4f602` and the earlier historical inventory found its occupancy table absent at the time of that inspection. The checkpoint does not establish an exportable, complete historical table in the active database. Full database transfer remains separately unauthorized. Do not treat the protected full DB dump candidate as an analytics export.

## S3 state and blockers

Checkpoint 09C verified `just4park-data-prod` and `just4park-backups-prod` in `us-east-1`, account `228281126655`: bucket-level Block Public Access fully enabled, SSE-S3 `AES256`, versioning enabled, and BucketOwnerEnforced. Small connectivity test objects were read back successfully. It also found no bucket policy, so TLS-only transport is not enforced. The CLI caller is IAM user `alon` with broad `AdministratorAccess`; there is no dedicated least-privilege data principal/profile. Those tests are not evidence that the analytics archive has been migrated or that application-container auth works.

This environment did not expose the required AWS documentation/agent-skill retrieval tools (`aws___search_documentation` and `aws___retrieve_skill`). Per `AGENTS.md`, AWS task operations must first load the matching AWS skill. In addition, using the available AdministratorAccess identity for application archival would violate the directive's least-privilege requirement. Therefore no S3 list/write/readback was attempted in this checkpoint. No actual migration manifest, S3 inventory, or uploaded byte/object counts exist yet.

The separate full PostgreSQL backup remains gated as documented in Checkpoint 09C: no TLS-only bucket policy and no scoped principal. Full database transfer still requires separate explicit authorization even after those safeguards are ready. Do not modify the active DB.

## Continuous ingestion, reader, model, and website

- Active GIS interval is configured to exactly 600 seconds by `scripts/poll_gis.py`; this checkpoint made no collector changes. Existing poller does not transmit a collection-cycle ID per prior checkpoints.
- No durable outbox, archive worker, retry/reconciliation path, or S3 context collector integration was implemented or activated. No duplicate collectors were created. No live collection cycle was observed for this checkpoint.
- No S3 historical reader or model cache was added. The V1 model expected SHA-256 remains `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216` per prior reports; it was not uploaded or loaded from S3. Prediction production release gate remains false.
- No website request or browser verification was performed. S3 → model → Search V2 → frontend is unverified.
- No AWS recurring-cost estimate is reported because no archive storage, request, or retrieval workload was measured or configured.

## Test results and outstanding acceptance evidence

No tests were run for this checkpoint. The prior Checkpoint 09C reports 3 focused backup-helper tests passed and Ruff passed; that helper is for full database backup and is intentionally gated, not a historical analytics migration worker.

Acceptance evidence not yet established: actual historical uploads, source-to-object reconciliation, S3 readback checksums, provenance/schema manifests, incremental outbox ingestion, two consecutive 600-second GIS cycles, retry/restart behavior, credential refresh in the application container, S3 historical reads, S3 model loading, website end-to-end behavior, and backup restore rehearsal.

## Exact monitoring commands

There is no protected archive health command yet. After a scoped principal and archive integration exist, these AWS CLI commands can provide a limited object listing and summary (they are not run here):

```sh
aws s3api list-objects-v2 --bucket just4park-data-prod --prefix historical/ --profile <scoped-data-profile> --region us-east-1
aws s3 ls s3://just4park-data-prod/ --recursive --summarize --profile <scoped-data-profile> --region us-east-1
```

They do not report pending outbox rows, export lag, collector state, model provenance, or credential-refresh status. Those require the protected diagnostic integration described by the directive.

## Next required steps

1. Make the AWS documentation/skill retrieval capability available and load the matching S3/IAM guidance.
2. Provision a scoped, refreshable data principal restricted to `just4park-data-prod` and required prefixes; establish the documented TLS-only bucket policy. Do not reuse the AdministratorAccess user for the application.
3. Complete a recursive, checksummed manifest of eligible analytics/research artifacts, excluding full database backups, credentials, user/appeals data, and synthetic fixtures. Reconcile duplicate source copies without deleting originals or repeated legitimate observations.
4. Implement and isolate-test the archive worker/outbox, reader, model cache, and monitoring before any active service replacement. Present exact migrations and activation/rollback steps if needed.
5. After safeguards and isolated validation, resume the already authorized historical analytics migration. Keep the separate full DB transfer, active DB migration, service replacement, and production prediction activation behind their stated authorization gates.
