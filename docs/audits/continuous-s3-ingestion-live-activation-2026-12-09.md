# Continuous S3 ingestion activation (2026-12-09)

## Runtime and migration

- Workspace branch: `devloper`; concurrent Appeals changes were present and left untouched.
- Pre-migration custom-format PostgreSQL backup: `/Users/alon/.just4park-backups/just4park-pre-s3-cutover-20261209T161250Z.dump` (3,740,615 bytes), SHA-256 `afa77c9c75abc2f8ebac176e59f90fdb41ccab428db4897ee51ea85e032b3573`. The archive listed 179 TOC entries and was restored into an isolated PostgreSQL instance for rehearsal.
- The candidate public-lots image was used to execute the exact Alembic upgrade against the restored backup: `b7c9d1e4f602` through `c5d6e7f8a901`, `d6e7f8a901b2`, `a7b8c9d0e1f2`, `f4c2a1d9e870`, to `b8c1d2e3f405`. Rehearsal retained 145 lots and 9,121 snapshots; the active database reports 145 lots and 9,591 snapshots after subsequent ingestion.
- Active DB revision: `b8c1d2e3f405`. Existing observations were retained.
- Replaced only the public-lots API and GIS poller as required. Exactly one GIS poller is running, with `GIS_POLL_INTERVAL_SECONDS=600` and restart policy `unless-stopped`. No Docker volumes were deleted.
- Current checks: API `/health` HTTP 200 on port 8002; frontend `http://127.0.0.1:5199/` HTTP 200; PostgreSQL accepts connections. Production prediction gate is `false`. Experimental model cache is enabled and checksum-pinned, though the live diagnostic reports its source as local cache.

## S3 security and identity

For only `just4park-data-prod` and `just4park-backups-prod` in `us-east-1`, verified versioning enabled, all Block Public Access flags enabled, `BucketOwnerEnforced`, SSE-S3 AES256, and TLS-only bucket policies. The GIS worker role is restricted to listing the `raw/gis/` and `analytics/gis/` prefixes and object get/put/version operations there (plus the pinned model object read). Its policy was amended with prefix-scoped `s3:ListBucket` after the first archive attempts could not distinguish missing keys from access denied. The separate backup role is restricted to `parking-analytics/backups/*`; no full database backup containing user or appeals data was sent to S3.

The active SDK uses STS assumed-role credentials. The host-side refresh probe observed the assumed-role expiry move from `16:46:10Z` to `17:01:30Z`; active container diagnostics reported the GIS worker role and an expiry timestamp. An earlier cycle's S3 failure retried and succeeded after the ListBucket policy correction. This verifies refresh and retry in the observed runtime, not recovery from every AWS outage mode.

## Consecutive live cycles

Both cycles were acquired by the existing 600-second poller, committed to PostgreSQL, uploaded by the durable outbox worker, and read back from the exact S3 object versions. Their scheduled times are 599.984 seconds apart. Raw object SHA-256 values are computed over downloaded compressed bytes; Parquet hashes are over downloaded object bytes.

| Field | Cycle 1 | Cycle 2 |
|---|---|---|
| Cycle ID | `0743606e-acd4-4fb7-9d08-7ccb9b1b121c` | `fad50f07-c36a-40d0-b782-fca8b7014f3d` |
| Scheduled UTC | `2026-12-09T16:25:41.623631Z` | `2026-12-09T16:35:41.607645Z` |
| Fetched UTC | `2026-12-09T16:25:45.684016Z` | `2026-12-09T16:35:55.194752Z` |
| Lots / committed snapshots / archived rows | 94 / 94 / 94 | 94 / 94 / 94 |
| Raw S3 key | `raw/gis/year=2026/month=12/day=09/collection_cycle_id=0743606e-acd4-4fb7-9d08-7ccb9b1b121c.json.gz` | `raw/gis/year=2026/month=12/day=09/collection_cycle_id=fad50f07-c36a-40d0-b782-fca8b7014f3d.json.gz` |
| Raw VersionId | `CIYKrnSRv9AF5anbRAbNzr5NyXaqWuG.` | `leIJAMYVeFYXZv4q8U_S755KHTkBJ2ZV` |
| Raw SHA-256 | `23235ef14abca061ddc7f720b9facf8b6fde953e1e16a146df75b07ff40d546f` | `5bd1615b3ba4dca0401820cff9fd8d623a9f01e2cfeba6884c8742c201c471f9` |
| Parquet S3 key | `analytics/gis/year=2026/month=12/day=09/collection_cycle_id=0743606e-acd4-4fb7-9d08-7ccb9b1b121c.parquet` | `analytics/gis/year=2026/month=12/day=09/collection_cycle_id=fad50f07-c36a-40d0-b782-fca8b7014f3d.parquet` |
| Parquet VersionId | `JGIs15hLzBwrHfaUWhwpoc.39Rmg1iys` | `iJd8XA3SMIkSusEHVEma0IabnoJgOiOD` |
| Parquet SHA-256 | `3969c259f7afa08b290bfd374f328fdbcaae2738783a907ca2a2b5c4b4714eb5` | `0b6233b41c32a4cdf1d5a3999d13fb6ce837e76bc9404487cf0375f9c2bf4c88` |
| S3 object upload UTC | `16:30:34Z` raw; `16:30:35Z` Parquet | `16:37:58Z` raw; `16:38:03Z` Parquet |
| Fetch-to-last-object lag | ~269.3 s | ~127.8 s |
| Outbox acknowledgement UTC | `16:30:34.403091Z` | `16:41:28.748707Z` |

Exact-version downloads confirmed 94 raw JSON records and 94 Parquet rows in each cycle; downloaded bytes matched the listed checksums and S3 metadata. At final inspection, PostgreSQL held 9,591 total snapshots; the outbox held five archived cycles / 470 records / 470 snapshots, with 0 pending and 0 failed. Historical rows predate the cycle-keyed outbox and are not counted in this live-cycle reconciliation; the historical S3 migration was not repeated.

## Remaining operational limits

- PostgreSQL logged a server-process exit followed by WAL recovery during this operation. Docker reported no OOM kill; the root cause is not established. One poller process exited 137 while its restart policy was `no`; it is now `unless-stopped`. The required consecutive cycles completed before this incident, and later cycles archived successfully.
- A full rollback failover drill did not pass: the running API image is retained as the rollback image and healthy, and the poller rollback image was exercised, but a temporary API smoke container did not become reachable. Do not treat this as a fully tested API rollback.
- Search V2 and traffic-aware ETA have timestamped HTTP 200 runtime logs after migration (`16:22:35Z`, `16:22:36Z`, `16:22:42Z`), before the later API replacement. No authenticated end-to-end request was repeated after replacement. Frontend rendering and API health were checked after replacement.
- The current image carries a stale source revision label (`1f34d5e-dirty`) while workspace `HEAD` is `f179001`; concurrent Appeals edits were preserved. Do not rebuild from a moving dirty checkout without reconciling those changes and producing a provenance-pinned image.
- No AWS-hosted collector was provisioned, and cloud-to-local synchronization is not implemented. Therefore collection still depends on the local host. EventBridge Scheduler plus Lambda at 10-minute cadence is the prepared low-cost direction; no billable resources were created. Before cutover, implement and verify S3-to-PostgreSQL sync, deploy and observe cloud cycles, then disable the local collector so there is exactly one collector. Approximate Lambda compute/request cost at 512 MiB and 15 seconds per invocation is under $0.01/month at 4,320 invocations before logs, S3, data transfer, GIS provider charges, and eligibility effects; Scheduler invocation volume is within its published free tier.
- Previously authorized local analytics cleanup removed 30 verified S3-backed files (67,166,993 logical bytes); filesystem available blocks increased by 70,900 KiB. Active model cache, database, source, and Docker volumes were retained.

## Rollback anchors

The retained tags `just4park-public-lots-service:rollback-checkpoint10-20261209` and `just4park-gis-poller:rollback-checkpoint10-20261209` point to the prior images. To roll back only these services, use the existing activation overlay and project environment, pin those tags for the two services, then run `docker compose up -d --no-deps public-lots-service gis-poller`. Do not roll the database revision backward; restore the verified local backup into an isolated/replacement database and validate it before any DB rollback cutover.
