# Cloud GIS Collector Phase 11 execution audit — 2026-12-10

## Result and scope

- Repository checkout: `/Users/alon/just4park`, branch `devloper`. No branch switch, push, merge, or production website deployment was performed.
- The dedicated GIS collector was already deployed in `us-east-1` in CloudFormation stack `just4park-gis-cloud-collector-v2` before this execution. The production schedule was already `ENABLED` at the start of this turn. It was left running to avoid an ingestion gap; the existing production validation and cutover were not undone or redeployed.
- The collector runs in AWS Lambda and writes to the existing versioned `just4park-data-prod` bucket. It has no PostgreSQL, Docker, or local API dependency.
- The isolated validation schedule was enabled through the existing CloudFormation stack, observed for three consecutive 10-minute cycles, then disabled through CloudFormation. Final stack status: `UPDATE_COMPLETE`; production `ScheduleState=ENABLED`; validation `TestScheduleState=DISABLED`.
- No historical S3 object, database row, local PostgreSQL database, Docker volume, or unrelated AWS resource was deleted. No RDS change was made.

## Template and AWS inventory

- `cfn-lint 1.62.0` on `infra/aws/just4park-gis-cloud-collector.yaml` passed for `us-east-1` with no findings.
- The deployed Lambda is `just4park-gis-collector`, Python 3.12, x86_64, 1024 MB, 120-second timeout, reserved concurrency 1. Its CloudFormation code is version pinned in the bucket. The two schedules use `rate(10 minutes)` in UTC with flexible windows off.
- Region inventory showed one Just4Park GIS Lambda and two schedules in the dedicated `just4park-gis` group: production enabled and isolated validation disabled at the final check. No ECS clusters were present. Other Lambda functions and schedules were unrelated and left untouched.
- The active local `gis-poller` container is exited since `2026-12-10T07:12:50Z`, with restart policy `no`; no host GIS poller process or running GIS poller container was found. `GIS_LOCAL_INGEST_ENABLED=false` is set on the local Public Lots runtime. Thus the only active collector fetching the municipal endpoint is the production AWS schedule.
- Public Lots also has `S3_ARCHIVE_ENABLED=true` for its separate outbox archive worker. That worker archives already-collected PostgreSQL `GISArchiveOutbox` rows; it does not fetch GIS. During this check its logs reported DB operational/timeout errors because the RDS endpoint was unreachable, so it could not run. The last successful DB outbox audit found all 37 cycles archived and none pending; current pending state could not be rechecked while RDS was unreachable.
- The Lambda execution role has no attached managed policies and one inline policy. It grants `GetObject`/`PutObject` only for production and validation GIS objects/manifests, prefix-constrained `ListBucket`, `PutMetricData` in `Just4Park/GIS`, writes to its exact log group, and `SendMessage` to its dedicated queue. It has no delete, database, or backup-bucket permissions. The Scheduler role can invoke only this function and send to its DLQ; its trust is restricted to the account's `just4park-gis` schedule group.

## Invocation and archive verification

Manual isolated invocation at scheduled time `2026-12-10T08:21:30Z` completed with Lambda status 200 and no function error. It archived 94 records (39 unknown occupancy records) under `validation/` and returned version IDs and SHA-256 values for the raw gzip JSON, Parquet, and manifest.

Three consecutive scheduled isolated cycles were verified from exact S3 object versions:

| Scheduled UTC | Fetched UTC | Records | Cycle ID | Raw JSON gzip | Parquet |
|---|---|---:|---|---|---|
| 08:22:08 | 08:22:52.649745 | 94 | `7f92c145-5e3f-5492-be8d-8e820784c1e5` | valid gzip/JSON; 94 payload rows | exact-version SHA-256 and metadata matched manifest; `PAR1` framing valid |
| 08:32:08 | 08:32:21.279978 | 94 | `a8aca064-8fd7-5237-aad0-20eb889a5c46` | valid gzip/JSON; 94 payload rows | exact-version SHA-256 and metadata matched manifest; `PAR1` framing valid |
| 08:42:08 | 08:42:21.107792 | 94 | `0e926d34-9260-5df0-b4ef-63c8ecd1d6b0` | valid gzip/JSON; 94 payload rows | exact-version SHA-256 and metadata matched manifest; `PAR1` framing valid |

For each cycle, the raw payload cycle ID, scheduled/fetched timestamps, and 94-record count matched its manifest. Manifest SHA-256 metadata matched the manifest bytes. Raw and Parquet exact-version reads matched their recorded SHA-256 values and S3 checksum metadata; all objects used SSE-S3 AES256. The production application reader independently parsed the latest production Parquet through PyArrow and returned 94 readings.

## Production writer and website integration

- Production Schedule remained enabled at a 600-second cadence. Production schedule timestamps `08:23:11Z`, `08:33:11Z`, and `08:43:11Z` each produced a verified manifest with 94 records. At the latest check, the manifest scheduled time was 08:43:11Z and fetch time was 08:44:01.786203Z.
- The running Public Lots container is configured with `GIS_S3_LATEST_ENABLED=true`, `GIS_LOCAL_INGEST_ENABLED=false`, and the dedicated scoped S3 credential process. It read the latest production manifest and Parquet as 94 readings. The live `occupancy_provider.get_occupancies` path resolved all 94 records as `source=live` without querying PostgreSQL; status distribution matched the S3 dataset. No prediction algorithm or model code was changed.
- `tests/public_lots_service/test_s3_occupancy_reader.py` and `tests/shared/test_search_v2_contract.py`: **18 passed**. The live occupancy-provider read also passed against actual S3 data.
- Full Search V2 HTTP/live prediction acceptance is blocked by current database reachability. From the running service container, TCP connection to the already configured RDS host timed out; Public Lots `/health` timed out and logs report a database health timeout. The frontend still returned HTTP 200 on port 5199. RDS is explicitly out of scope, so no database, security-group, or Compose database change was made. The occupancy-provider/Search V2 integration path is verified, but full candidate search and prediction output could not be exercised against the live application database.
- The broader `test_occupancy_provider.py` / `test_search_v2_endpoint.py` run hit the repository's explicit fixture guard: `JUST4PARK_DATABASE_CLASS=test` was not configured. Those tests drop and recreate all tables in their designated test database. I did not override the guard or authorize destructive test-database operations.

## No local history accumulation

The preserved local PostgreSQL database reported 12,602 `occupancy_snapshots` and a maximum `fetched_at` of `2026-12-10 07:05:39.437218+00`. Repeated checks showed the same count and maximum timestamp after the collector cutover. The local `pgdata` volume and PostgreSQL container were left intact. The cloud collector writes only S3 and cannot write to local PostgreSQL.

## Monitoring, errors, and alert delivery

- CloudWatch alarms for Lambda errors, no successful production collection for 20 minutes, and visible DLQ messages all reported `OK` at the final check. The SQS DLQ had 0 visible, in-flight, or delayed messages.
- In the final 30-minute metrics window, production custom success points were 1 per 10-minute period, validation points recorded the three scheduled cycles plus the manual cycle, and Lambda error metrics were zero in all three periods.
- One initial Lambda invocation at 06:45 UTC failed with `AccessDenied` on `s3:ListBucket` because the deployment role lacked that permission. The complete CloudWatch event showed the failure at `_read_optional` when checking the raw key. CloudFormation updated the collector role at 06:47 UTC to add prefix-constrained `ListBucket`; subsequent production and validation cycles succeeded.
- The SNS alarm topic has **0 subscriptions** (`AlarmEmail` is empty). Alarm state is monitored in CloudWatch, but no email or other SNS delivery is configured. No email address was invented or subscribed.

## Cost estimate

Observed Lambda duration is about 1.5 seconds at 1 GB. At 144 production invocations/day, that is approximately 4,320 invocations/month. Using published us-east-1 list prices, the estimate is about **$0.11/month Lambda compute**, under **$0.001/month Lambda request charges**, and about **$0.07/month S3 PUT plus $0.01/month S3 GET requests** (roughly **$0.19/month** combined before metrics, alarms, logs, taxes, account free-tier consumption, or discounts). EventBridge Scheduler's 4,320 monthly invocations are below the published 14 million monthly free allowance. At current object sizes, versioned raw, Parquet, and latest-manifest objects add about 0.14 GB/month; storage charges accumulate because retention/deletion was not enabled.

Cost Explorer returned no service rows for 2026-12-10 yet. For 2026-12-01 through 2026-12-09, it returned shared-account totals of $0.000087 for Lambda and $0.009269 for S3; the collector was not deployed during that interval, so those values are not attributed to this workload.

Pricing references: [Lambda pricing](https://aws.amazon.com/lambda/pricing/), [EventBridge pricing](https://aws.amazon.com/eventbridge/pricing/), [S3 pricing](https://aws.amazon.com/s3/pricing/).

## Rollback

1. Keep the CloudFormation production schedule enabled while the Public Lots database endpoint is unreachable; it is currently the only GIS collector and preserves fresh S3 occupancy.
2. When a local database/API endpoint is healthy and ready to accept GIS writes, update stack `just4park-gis-cloud-collector-v2` with `ScheduleState=DISABLED` and verify the production schedule is disabled. Wait for any in-flight Lambda invocation to finish.
3. Only then set `GIS_LOCAL_INGEST_ENABLED=true` and start the local poller using the existing root Compose project and its recorded private overrides. Verify the intended database identity, one new local snapshot, and healthy Search V2 before relying on the local collector.
4. To return to AWS collection, stop the local poller first, verify it is exited with restart policy `no`, then set `ScheduleState=ENABLED` through CloudFormation. Keep S3 reads enabled.
5. Preserve local PostgreSQL and all history throughout. Do not replay/delete old history as part of this writer switch; deterministic cycle IDs make a retried cloud event idempotent.

## Final state

Production cloud collection remains active every 600 seconds; isolated validation is disabled; the local GIS poller is stopped; local PostgreSQL is intact and no longer accumulating GIS history; S3 is the live occupancy source for Public Lots; and no unrelated AWS resource, model, prediction algorithm, branch, or Docker volume was modified or removed.
