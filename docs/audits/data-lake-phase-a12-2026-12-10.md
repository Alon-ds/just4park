# Phase A12 - GIS data lake audit and deployment record

**Date:** 2026-12-10 (Asia/Jerusalem)  
**Workspace:** `/Users/alon/just4park`  
**Branch:** `devloper`  
**Region:** `us-east-1`  
**Status:** Implementation prepared and validated, but AWS deployment rolled back because CloudFormation resource provisioning failed with invalid security-token errors. Production collection was not changed.

## Production collection audit

At the latest verification, the production EventBridge Scheduler `just4park-gis/just4park-gis-every-10min` was `ENABLED`, `rate(10 minutes)`, flexible window `OFF`, retry limit 2, and 600-second maximum event age. It targets the existing GIS Lambda and dedicated failure queue. The disabled validation schedule remained disabled. In the Dec 10 raw prefix, 39 current-format S3 cycles were verified from `2026-12-10T07:13:11Z` through `2026-12-10T13:33:11Z`, all exactly 600 seconds apart, with no gap. They contain 3,666 observations, all 94 lots per cycle, and 1,521 UNKNOWN statuses (41.49%). Twenty other raw objects in that date prefix have no current-format cycle record count and were excluded from the live-cycle totals.

The latest S3 manifest identifies cycle `16124459-d719-52cf-8d19-923c028872ce`, scheduled `2026-12-10T13:33:11Z`, fetched `2026-12-10T13:34:02.545757Z`, with 94 rows / 39 UNKNOWN. Its raw key is `raw/gis/year=2026/month=12/day=10/collection_cycle_id=16124459-d719-52cf-8d19-923c028872ce.json.gz` (version `syZT7Bbh7GoJakGNbPUUE8A89dvIDY.3`, SHA-256 `55e349896151c349d245f4d44db3592ccb4f45b61d5b4df85c60693dbe739eb9`); its Parquet key is `analytics/gis/year=2026/month=12/day=10/collection_cycle_id=16124459-d719-52cf-8d19-923c028872ce.parquet` (version `HeyEBDm7j7oTVbH8K5c3HPO2WE0L5OkU`, SHA-256 `ac3468206a6a3bcbaac7ad73cfdb6ded61b664c387a7e42adc6ea056ec0baa91`). The previously reported 22-cycle window (`07:13:11Z` through `10:43:11Z`) is a subset: 2,068 observations and 858 UNKNOWN statuses; the latest cycle at that point was `fa280df8-5086-5c66-a324-8d41c6ca97a9`, fetched `2026-12-10T10:44:01.851560Z`.

For the same 22 cycles, read both formats by their exact S3 VersionIds and compared every normalized record field. All 2,068 JSON records matched all 2,068 Parquet rows; zero mismatches. Independently checked all 22 manifests and 44 raw/Parquet object versions. Every object VersionId, `sha256` metadata value, and collection-cycle metadata matched its manifest. The raw and Parquet payloads report the same cycle ID and row count.

Quality across the 39 latest current-format cycles:

| Measure | Result |
| --- | ---: |
| Records per cycle | 94 in all 39 cycles |
| Duplicate lot rows | 0 |
| Missing lot IDs | 0 |
| UNKNOWN occupancy | 1,521 / 3,666 (41.49%) |
| Missing provider observation time | 78 / 3,666 (2.13%) |
| Mean schedule-to-fetch delay | 51.20 seconds |
| Maximum schedule-to-fetch delay | 66.05 seconds |

Raw payload analysis explains the quality counts. In the earlier 22-cycle subset, each cycle had 39 UNKNOWN rows: 37 carried the provider status `פעיל` ("active"), which is not an occupancy status in the collector's explicit status map, and two had no usable `tr_status_chenyon` timestamp. Across all 39 current-format cycles this is 1,443 status-only UNKNOWN rows plus 78 without a usable timestamp. Each cycle's two missing `observed_at` values come from nonpositive provider epoch values; the raw field was `0`, rather than absent. The collector correctly leaves these as UNKNOWN rather than interpreting "active" as "available". For valid timestamps, the code's `Asia/Jerusalem` normalization yielded observation times about 83.5 to 99.9 seconds before fetch time in the verified sample. No collection code was changed.

The Lambda is Active, Python 3.12, 1,024 MiB, timeout 120 seconds. CloudWatch's recent `RecordsCollected` points at `12:45Z`, `12:55Z`, `13:05Z`, and `13:15Z` were each 94. The full custom log group is `/just4park/collector/just4park-gis-cloud-collector-v2`, with 14-day retention. It recorded one initial 06:45Z AccessDenied because the role lacked `s3:ListBucket`; the complete error was read. The role policy was subsequently updated with `s3:ListBucket` scoped to GIS prefixes. No further error record appeared in the 24-hour search, and subsequent scheduled cycles succeeded.

The collector execution role has no attached managed policies and one inline policy. It grants list only on the just4park data bucket with GIS prefix conditions, object get/put only under raw, analytics, validation, and latest-manifest keys, metrics publication only in `Just4Park/GIS`, logs only to its dedicated log group, and SQS send only to its failure queue. It has no S3 delete permission.

## Historical reconciliation

The latest read-only PostgreSQL query returned 12,602 `occupancy_snapshots`: 9,121 with null cycle ID and 3,481 across 37 cycle IDs. All 37 outbox rows are archived; pending count is zero. The existing content-level reconciliation in [cloud-gis-phase11-2-handoff-2026-12-10.md](cloud-gis-phase11-2-handoff-2026-12-10.md) matched `4,421 + 4,042 + 658 + 3,481 = 12,602` observations to their exact S3 exports and object versions, with no mismatches. This Phase A12 did not change database rows or remove local data.

## Storage and schema audit

The latest complete inventory found 230 current objects / 189,520,503 bytes (about 180.72 MiB), 275 object versions / 189,554,452 version-bytes, and no delete markers. The `raw/gis/` prefix had 82 objects / 1,524,268 bytes; `analytics/gis/` had 76 Parquet objects / 829,548 bytes. The 76 Parquet files include 37 archived local cycles and 39 cloud cycles. PyArrow found three compatible schema variants: 36 files with the older 11-field schema, one 11-field file with a null-typed legacy field, and 39 files with the current 20-field collector schema. All files were read successfully. A nullable superset schema and `COALESCE(occupancy_status, status, 'UNKNOWN')` preserve older files without changing the reader or collector.

The bucket is in `us-east-1`, versioning is enabled, SSE-S3 is configured, all four Block Public Access controls are true, and no lifecycle configuration exists. No expiration or deletion rule was added. Existing historical export object paths are preserved and are cataloged separately in the proposed bronze schema.

Measured raw+Parquet payload size over the 22 scheduled cycles was 691,543 bytes, or 31,434 bytes per cycle on average. At 144 cycles per day, projected new raw+Parquet storage is approximately 135.8 MB per 30 days and 1.65 GB per year, before changes in source payload size. The current Parquet files average about 9.8 KB each; compaction should write a separate analytical dataset so the collector's small immutable objects remain compatible with the current S3 reader.

## Data quality and research design

The deployment template defines a dedicated Glue database with catalog tables over existing raw GIS JSON, normalized GIS Parquet, and the three immutable historical exports (COPY text, CSV, and Parquet). Partition projection follows the existing year/month/day key structure. SQL views normalize the historical exports with `UNION ALL` to preserve genuine repeated observations, create the daily quality report, provide daily occupancy statistics, and keep cycle quality metrics. The research view exposes both observation and fetch timestamps; experiments must build features as of a training cutoff and keep targets strictly in the future. Existing context, forecast, evaluation, and training prefixes remain separate; no model, weights, feature computation, weather ranking, or prediction behavior was changed.

The daily report and SQL examples are in `sql/data_lake/`. The SQL reports cycle gaps, row completeness, duplicate lot IDs, missing timestamps, and UNKNOWN rates. No scheduled report output object is created; operators can run the daily query in the dedicated workgroup. An optional email parameter remains empty. The proposed SNS topic has no guessed endpoint, and email will only be subscribed if a valid owner address is provided and confirmed.

## Proposed dedicated resources

The CloudFormation template `infra/aws/just4park-data-lake-a12.yaml` creates only a dedicated Glue database/tables, Athena workgroup, encrypted SNS alert topic, two GIS quality alarms, and an optional email subscription. It does not create or modify a bucket, collector, Scheduler, RDS resource, or shared service. The workgroup enforces SSE-S3 query-result encryption and a 50,000,000-byte maximum scan per query. Quality alarms use existing collector metrics: fewer than 94 records or at least 47 UNKNOWN records in a 94-record cycle.

Local `cfn-lint` and AWS `CloudFormation ValidateTemplate` passed. The owner explicitly authorized skipping cfn-guard and prohibited installing tools; a manual review found no IAM resources or wildcard S3 grants in this stack, confirmed the existing bucket's TLS-only deny policy, SSE-S3, versioning, and all four public-access blocks, and reviewed the topic policy's source-account and alarm-ARN conditions. CloudTrail has no active trail in `us-east-1`; account Event History is accessible, but durable CloudTrail delivery/log-file integrity was not available and was not added per restriction.

A dedicated CREATE change set (`a12-initial-create-20261210`) passed CloudFormation `ValidateTemplate`, completed with 11 additions only, and had no validation-error events. Execution started, but resource provisioning failed: the complete stack events report `The security token included in the request is invalid` for `ResearchWorkGroup` (`AWS::Athena::WorkGroup`), `GisLakeDatabase` (`AWS::Glue::Database`), and `DataQualityAlarmTopic` (`AWS::SNS::Topic`). CloudFormation completed automatic rollback at `2026-12-10T13:32:40Z` with stack status `ROLLBACK_COMPLETE`. Post-rollback inventory confirmed no `just4park_gis_lake` database, no `just4park-research` workgroup, no A12 SNS topic, and no A12 quality alarms. The pre-existing Glue database/table inventory and Athena `primary` workgroup remain. No Athena DDL or SQL query could run, so there are no query results or bytes-scanned measurements. No further deploy attempt was made.

## Cost record

Cost Explorer for November 2026 reported `$0.00` for AWS Glue, `$0.00` for CloudWatch, and `$0.002833` for Amazon S3 across the entire AWS account; these are not attributable to just4park's bucket. No Amazon Athena service charge appeared in that month. This failed deployment produced no retained resources and ran no Athena queries, so no A12 query or steady-state resource cost is attributable. If deployed, Glue Data Catalog metadata is below its 1,000,000 object and 1,000,000 request free tiers; Athena pricing is per scanned TB, with a 10 MB minimum and the planned workgroup limiting each query to 50 MB; two standard CloudWatch alarms estimate roughly `$0.20/month` before free tier. The existing S3 sample projects 135.8 MB per 30 days / 1.65 GB per year of new raw and Parquet data. AWS pricing references: [Athena](https://aws.amazon.com/athena/pricing/), [Glue](https://aws.amazon.com/glue/pricing/), [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/), [S3](https://aws.amazon.com/s3/pricing/).

## No-change record

The CloudFormation stack and its change set are the only A12 AWS deployment attempt. The stack rolled back completely; no catalog, workgroup, SNS topic, alarms, bucket, IAM identity, collector, or schedule changes remain. Production collection remained enabled and untouched. No local historical data, Docker volume, RDS setting, shared Compose configuration, model, or prediction algorithm was changed. No branch switch, merge, or push occurred.
