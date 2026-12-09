# Continuous S3 ingestion activation review

**Prepared:** 2026-12-09 (Asia/Jerusalem)  
**Checkout:** `/Users/alon/just4park`, branch `devloper`  
**Decision:** activation package prepared; do not execute until owner approves the active database migration and replacement of the two existing service containers.

## Live evidence

### Existing collector

The active `just4park-gis-poller-1` belongs to Compose project `just4park`, uses the root checkout, has image revision `ed403fe-dirty`, and has run since `2026-12-08T22:19:17Z`. Its configured interval is 600 seconds. Successful ingest calls from the running image were observed at:

| PostgreSQL fetched_at UTC | Poller log UTC | Rows/lots |
|---|---|---:|
| 2026-12-09 14:35:47.659976 | 14:35:48.525714 | 94 / 94 |
| 2026-12-09 14:45:50.158132 | 14:45:50.837280 | 94 / 94 |
| 2026-12-09 14:55:51.748243 | 14:55:52.239756 | 94 / 94 |

These are three consecutive successful local collection cycles, roughly 600 seconds apart. A read timeout occurred at 14:25 UTC; the poller continued and later cycles succeeded. The running container's `/app/scripts/poll_gis.py` is the older sleep-after-completion implementation and does not attach cycle UUID/scheduled-time headers or retry a cycle with the same ID. The current checkout source now has fixed 600-second monotonic scheduling, cycle IDs, and bounded same-cycle retries; that source is not in the running image.

### Database and S3 archive state

A read-only query of active PostgreSQL returned 8,557 rows, 8,005 distinct `(lot_id, observed_at, source)` identities, 145 lots, and latest `fetched_at=2026-12-09T14:55:51.748243Z`. Alembic revision is `b7c9d1e4f602`. `public.gis_archive_outbox` and `public.gis_archive_watermark` are absent. Therefore the active commits have no durable S3 outbox records.

A paginated live S3 listing via the mounted custom-process profile found:

- `analytics/gis/`: **0 objects**
- `raw/gis/year=`: **0 objects**
- `raw/gis/`: **6 objects**, all checksum-addressed historical migration artifacts listed below. No S3 key has a collection cycle ID.

| S3 key | Last modified UTC | Bytes | SHA-256 |
|---|---|---:|---|
| `raw/gis/sha256/1864324557ce8dbbeeec0a124016898544c11eebc07cbc42f3ae4eec643d7d0c/current_occupancy_context.csv` | 2026-12-09 14:33:46 | 124,030 | `1864324557ce8dbbeeec0a124016898544c11eebc07cbc42f3ae4eec643d7d0c` |
| `raw/gis/sha256/80041e9dfb1dd03bc634fa0b0fa573c91fa8c948a1e4613273c9363d01270532/gis_layer_970_retrieval_20261209.json` | 2026-12-09 14:33:11 | 108,237 | `80041e9dfb1dd03bc634fa0b0fa573c91fa8c948a1e4613273c9363d01270532` |
| `raw/gis/sha256/88118f2654293cc1c202ca20bda7c78b4e1b3310e1f4a22774cf20296df2e408/gis_layer_853_retrieval_20261209.json` | 2026-12-09 14:33:08 | 145,371 | `88118f2654293cc1c202ca20bda7c78b4e1b3310e1f4a22774cf20296df2e408` |
| `raw/gis/sha256/cc4cf42521c89e6edf4132286453ac91b8892da850353429b543238bdbf8cc3b/gis_layer_852_retrieval_20261209.json` | 2026-12-09 14:33:06 | 152,995 | `cc4cf42521c89e6edf4132286453ac91b8892da850353429b543238bdbf8cc3b` |
| `raw/gis/sha256/e21ccfeb5112dadb54b93449ea83031ca78ffc2b5a7f11b9496265a5b7ff4d0f/gis_layer_410_retrieval_20261209.json` | 2026-12-09 14:33:04 | 1,780 | `e21ccfeb5112dadb54b93449ea83031ca78ffc2b5a7f11b9496265a5b7ff4d0f` |
| `raw/gis/sha256/fe00fc052a0717346905b1f7ef8f8d1b5601a2a82905a9e9a097c5b9ece6fbd5/gis_layer_970_checkpoint04.json` | 2026-12-09 14:33:13 | 68,429 | `fe00fc052a0717346905b1f7ef8f8d1b5601a2a82905a9e9a097c5b9ece6fbd5` |

These six historical objects were last modified between 14:33:04Z and 14:33:46Z. This differs from live collection: successful DB commits continued at 14:35, 14:45, and 14:55 UTC, with no cycle archive objects. **PostgreSQL-to-S3 row reconciliation is therefore 8,557 local rows versus zero continuous-cycle archives; archived cycle rows are 0, not equal to local observations.** Historical migration files are not counted as new-cycle evidence.

### Credential refresh

The host `com.just4park.routing-credentials` LaunchAgent is installed with a 300-second interval, reports 66 runs and last exit code 0. Its log records repeated `credentials_refresh=refreshed` outcomes and near-expiry UTC expirations. The refresh script validates the exported credential identity through STS before atomic replacement. A live S3 prefix listing using the mounted `custom-process` profile also succeeded. Credential values were not read into this report.

This proves host-side refresh and current custom-process access. It does not prove refresh inside the running public-lots image: the running image predates the private S3 credential-session implementation and archive worker. The source implementation explicitly resolves S3 through the custom process and excludes environment credentials from its private resolver so the separate Amazon Location credential path remains isolated.

## Activation changes prepared

`compose.s3-archive-activation.yml` is an opt-in overlay and is not in the active `COMPOSE_FILE`. A read-only `docker compose config` render with the overlay confirmed:

```text
S3_DATA_BUCKET=just4park-data-prod
S3_ARCHIVE_ENABLED=true
AWS_S3_CONFIG_FILE=/run/j4p-aws/routing-config
AWS_S3_CREDENTIALS_FILE=/dev/null
```

It defines one existing `gis-poller` service and no duplicate collector. The public-lots service's root configuration already mounts the host credential directory read-only at `/run/j4p-aws`. The new source implementation uses a PostgreSQL transactional outbox; no change to the poll interval is required.

Before activation, review the complete pending migration chain `b7c9d1e4f602` → `f4c2a1d9e870`, take and verify a fresh backup, and approve applying the migration to the active development database. Also resolve the bucket's missing TLS-only bucket policy and provision a least-privilege S3 worker identity. The migration transfer used a broad owner identity; that identity is not appropriate for continuous service use.

## Owner-approved activation commands

Run only after owner approval of active DB mutation and service replacement, and after the S3 principal/policy prerequisite is satisfied. These commands retain the current Compose file set by appending the opt-in overlay; they do not add another poller.

```sh
JUST4PARK_DATABASE_CLASS=development uv run alembic upgrade f4c2a1d9e870

export COMPOSE_FILE="${COMPOSE_FILE}:$(pwd)/compose.s3-archive-activation.yml"
docker compose config -q
docker compose build public-lots-service gis-poller
docker compose up -d --no-deps public-lots-service gis-poller
```

After replacement, verify project/container labels, source revision, ports, health, and exactly one `gis-poller`. Then observe two consecutive actual 600-second cycles. For each cycle, record `collection_cycle_id`, scheduled/fetched timestamps, outbox counts, raw JSON and Parquet object keys, returned VersionIds, and SHA-256 readback. Compare the outbox's archived record/snapshot totals and identities to PostgreSQL before declaring reconciliation. Keep local collection enabled until two cycles and count checks pass; do not run a second collector.

## AWS-hosted 24/7 path

A hosted collector cannot safely call this laptop's Postgres endpoint or rely on the host LaunchAgent. The recommended independent deployment remains EventBridge Scheduler invoking a short Lambda that fetches public GIS, writes versioned checksum-verified S3 raw/Parquet batches, and uses a role scoped to the archive prefix, retries/DLQ, and failure alarms. The local app's current occupancy path must be explicitly decided (local DB sync or a new S3-backed reader) before cutover. No AWS resource was created, and there is no hosted 24/7 collector yet. Do not cut over until hosted cycles reconcile and local UI behavior remains verified.
