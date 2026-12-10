# Phase A12 - GIS data lake audit and deployment record

**Date:** 2026-12-10 (Asia/Jerusalem)  
**Workspace:** `/Users/alon/just4park`  
**Branch:** `devloper`  
**Region:** `us-east-1`  
**Status:** AWS deployment pending the requested CloudFormation compliance-tool decision; production collection was not changed.

## Production collection audit

Read the 22 available versions of `s3://just4park-data-prod/manifests/gis/latest.json`. They cover scheduled cycles from `2026-12-10T07:13:11Z` through `2026-12-10T10:43:11Z` at exactly 600-second intervals. There are 22 distinct cycle IDs and schedule timestamps, with no missing interval in this window. Each manifest reports 94 lots. The 22 cycles contain 2,068 observations and 858 UNKNOWN statuses (41.49%). The newest verified cycle was `fa280df8-5086-5c66-a324-8d41c6ca97a9`, scheduled `10:43:11Z`, fetched `10:44:01.851560Z`, with 94 rows and 39 UNKNOWN.

For the same 22 cycles, read both formats by their exact S3 VersionIds and compared every normalized record field. All 2,068 JSON records matched all 2,068 Parquet rows; zero mismatches. Independently checked all 22 manifests and 44 raw/Parquet object versions. Every object VersionId, `sha256` metadata value, and collection-cycle metadata matched its manifest. The raw and Parquet payloads report the same cycle ID and row count.

Quality across the verified cycles:

| Measure | Result |
| --- | ---: |
| Records per cycle | 94 in all 22 cycles |
| Duplicate lot rows | 0 |
| Missing lot IDs | 0 |
| UNKNOWN occupancy | 858 / 2,068 (41.49%) |
| Missing provider observation time | 44 / 2,068 (2.13%) |
| Mean schedule-to-fetch delay | 50.57 seconds |
| Maximum schedule-to-fetch delay | 51.34 seconds |

UNKNOWN remains distinct from known statuses. Of the 858 UNKNOWN readings, 44 also lack a usable provider observation timestamp; the remaining UNKNOWN values reflect source status normalization rather than a fabricated known status.

The production EventBridge schedule `just4park-gis/just4park-gis-every-10min` is `ENABLED`, uses `rate(10 minutes)`, and targets `just4park-gis-collector`. The separate validation schedule is `DISABLED`. The Lambda is Active, Python 3.12, 1,024 MiB, timeout 120 seconds. CloudWatch has an existing 20-minute no-success alarm, Lambda error alarm, and DLQ-visible alarm; all were `OK` when read. The inspected four-hour metric window showed successful collection samples with 94 records and 39 UNKNOWN per cycle, with no subsequent Lambda errors after the initial deployment error. The full custom log group is `/just4park/collector/just4park-gis-cloud-collector-v2`, with 14-day retention. It recorded one initial 06:45Z AccessDenied because the role lacked `s3:ListBucket`; the complete error was read. The role policy was subsequently updated with `s3:ListBucket` scoped to GIS prefixes. No further error record appeared in the 24-hour search, and the subsequent scheduled cycles succeeded.

The collector execution role has no attached managed policies and one inline policy. It grants list only on the just4park data bucket with GIS prefix conditions, object get/put only under raw, analytics, validation, and latest-manifest keys, metrics publication only in `Just4Park/GIS`, logs only to its dedicated log group, and SQS send only to its failure queue. It has no S3 delete permission.

## Historical reconciliation

The latest read-only PostgreSQL query returned 12,602 `occupancy_snapshots`: 9,121 with null cycle ID and 3,481 across 37 cycle IDs. All 37 outbox rows are archived; pending count is zero. The existing content-level reconciliation in [cloud-gis-phase11-2-handoff-2026-12-10.md](cloud-gis-phase11-2-handoff-2026-12-10.md) matched `4,421 + 4,042 + 658 + 3,481 = 12,602` observations to their exact S3 exports and object versions, with no mismatches. This Phase A12 did not change database rows or remove local data.

## Storage and schema audit

At the latest complete bucket inventory, `just4park-data-prod` held 196 current objects / 188,987,059 bytes (180.21 MiB), plus 224 total object versions / 189,008,241 bytes and no delete markers. The `raw/` prefix had 65 objects / 1,244,574 bytes; `analytics/gis/` had 59 Parquet objects / 575,798 bytes. The 59 Parquet files include 37 archived local cycles and 22 cloud cycles. PyArrow found three compatible historical schema variants: 36 files with the older 11-field schema, one 11-field file with a null-typed legacy field, and 22 files with the current 20-field collector schema. All files were read successfully. A nullable superset schema and `COALESCE(occupancy_status, status, 'UNKNOWN')` preserve older files without changing the reader or collector.

The bucket is in `us-east-1`, versioning is enabled, SSE-S3 is configured, all four Block Public Access controls are true, and no lifecycle configuration exists. No expiration or deletion rule was added. Existing historical export object paths are preserved and are cataloged separately in the proposed bronze schema.

Measured raw+Parquet payload size over the 22 scheduled cycles was 691,543 bytes, or 31,434 bytes per cycle on average. At 144 cycles per day, projected new raw+Parquet storage is approximately 135.8 MB per 30 days and 1.65 GB per year, before changes in source payload size. The current Parquet files average about 9.8 KB each; compaction should write a separate analytical dataset so the collector's small immutable objects remain compatible with the current S3 reader.

## Data quality and research design

The deployment template defines a dedicated Glue database with catalog tables over existing raw GIS JSON, normalized GIS Parquet, and the three immutable historical exports (COPY text, CSV, and Parquet). Partition projection follows the existing year/month/day key structure. SQL views normalize the historical exports with `UNION ALL` to preserve genuine repeated observations, create the daily quality report, provide daily occupancy statistics, and keep cycle quality metrics. The research view exposes both observation and fetch timestamps; experiments must build features as of a training cutoff and keep targets strictly in the future. Existing context, forecast, evaluation, and training prefixes remain separate; no model, weights, feature computation, weather ranking, or prediction behavior was changed.

The daily report and SQL examples are in `sql/data_lake/`. The SQL reports cycle gaps, row completeness, duplicate lot IDs, missing timestamps, and UNKNOWN rates. No scheduled report output object is created; operators can run the daily query in the dedicated workgroup. An optional email parameter remains empty. The proposed SNS topic has no guessed endpoint, and email will only be subscribed if a valid owner address is provided and confirmed.

## Proposed dedicated resources

The CloudFormation template `infra/aws/just4park-data-lake-a12.yaml` creates only a dedicated Glue database/tables, Athena workgroup, encrypted SNS alert topic, two GIS quality alarms, and an optional email subscription. It does not create or modify a bucket, collector, Scheduler, RDS resource, or shared service. The workgroup enforces SSE-S3 query-result encryption and a 50,000,000-byte maximum scan per query. Quality alarms use existing collector metrics: fewer than 94 records or at least 47 UNKNOWN records in a 94-record cycle.

Local `cfn-lint` passed and AWS `CloudFormation ValidateTemplate` passed on the final template. CloudTrail `DescribeTrails` returned no trails in `us-east-1`, so CloudFormation deployment auditability would be reduced. No AWS data lake resources were deployed in this record. The `aws-cloudformation` skill requires cfn-guard compliance checking by default and requires owner choice before installing it. Neither cfn-guard nor guardpycfn is installed; the user was asked whether to proceed without it or authorize installation. No environment tool was installed.

## Cost record

Cost Explorer for November 2026 reported `$0.00` for AWS Glue, `$0.00` for CloudWatch, and `$0.002833` for Amazon S3 across the entire AWS account; these are not attributable to just4park's bucket. No Amazon Athena service charge appeared in that month. The active S3 objects total 180.17 MiB today. The estimate for the proposed data lake is usage-based: Glue Data Catalog is far below its first 1,000,000 metadata objects free allowance; Athena charges by scanned bytes, and its workgroup caps each query at 50 MB; two standard CloudWatch quality alarms have a list-price estimate near `$0.20/month` before account free tier; S3 storage and query-result costs depend on growth and query volume. AWS pricing references: [Athena](https://aws.amazon.com/athena/pricing/), [Glue](https://aws.amazon.com/glue/pricing/), [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/), [S3](https://aws.amazon.com/s3/pricing/).

## No-change record

No AWS resources were changed by this Phase A12 deployment work. Production collection remained enabled and untouched. No local historical data, Docker volume, RDS setting, shared Compose configuration, model, or prediction algorithm was changed. No branch switch, merge, or push occurred.
