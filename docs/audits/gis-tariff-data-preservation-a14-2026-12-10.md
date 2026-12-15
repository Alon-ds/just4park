# GIS tariff data preservation — A14

## Finding

Tariff loss occurs in cloud normalization, not in the municipal response or the immutable raw archive. The collector requests `outFields=*` and writes the complete provider response under `raw_source_payload`. The normalized row previously attempted to parse tariff values as floats and omitted tariff windows and monthly fields; the Parquet writer repeated that reduced schema.

The latest checked cloud cycle is `9fde6c2b-db2b-54aa-97e3-97459ea302ae` (fetched 2026-12-10 14:04:01 UTC). Its raw S3 version is `OUA6joVA_vJbBpn6_NrnGLBRrcwagz4J`, SHA-256 `7400efd491ab9a57ede99df3b35de3f8512e5b4f16f46f041702d75c20584160`. It contains 94 source features and 28 original attribute names per sample record. The exact Parquet v1 version is `_1MY4CDcTKm_e7N_ESlafiXCl_.bKZvH`, SHA-256 `152548cad24872b62c6c33ef15e85334a0272ad0fd94758e300bf69322165b7b`.

| Original GIS field | Cloud raw source values (94 lots) | Old normalized rows |
| --- | ---: | ---: |
| `taarif_yom` | 92 | numeric parser yielded 0; text was omitted |
| `chalon_taarif_yom` | 9 | omitted |
| `taarif_layla` | 6 | numeric parser yielded 0; text was omitted |
| `chalon_zman_taarif_layla` | 3 | omitted |
| `taarif_yomi` and daily window | 0 | omitted |
| Monthly day/night text and windows | 0 | omitted |
| `hearot_taarif` | 62 | 62 retained |
| `date_import` | 0 | 0 |

The old Parquet v1 contract has 20 columns and contains numeric day/night/daily prices, notes, and occupancy fields, but not tariff source text or windows. The legacy local GIS schema (`gis_client.py`) maps all day/night/daily/monthly text and windows. Its 07:05 raw archive has 94 normalized records and retains 92 day-text, 9 day-window, 6 night-text, 3 night-window, and 62 note values. It does not contain `raw_source_payload`; recovery uses its already preserved normalized tariff fields.

## Schema v2 and recovery

`handler.py` now writes schema version 2 to a separate immutable `analytics/gis-v2/` prefix. It retains v1 objects and keeps the occupancy columns, timestamps, source IDs, and `UNKNOWN` behavior. Raw objects continue to store the complete GIS response and now also carry source tariff text/window fields in normalized `records`.

Replaying an existing deterministic collection event reads and verifies the existing raw S3 object, upgrades only its in-memory normalized view, and writes the deterministic v2 Parquet key. It never refetches the provider for an archived cycle and never overwrites v1 Parquet. Repeating the same event verifies/reuses the same v2 content. The 14:04 cloud raw source can recover tariff fields for all 94 lots; fields absent at source (monthly fields and `date_import` in this cycle) remain null. No prices or dates are inferred.

The Glue v1 table remains unchanged for old Parquet. A separate nullable v2 table catalogs the new prefix. The cloud collector template's scoped read/write/list permissions include only the new v2 prefix in production and validation, with no delete permission. Changes are local IaC only; no stack was updated.

## Monthly reconciliation

`tariff_reconciliation.py` fingerprints the explicit numeric and text tariff fields, windows, notes, and source-import timestamp. It emits only changed lot evidence and includes cycle/fetch/source timestamps. Its deterministic gzip snapshot and cycle-scoped S3 key make retries reproducible and preserve append-only history. Missing values remain null.

The helper is included in the Lambda package, but no monthly trigger or S3 write was run. Proposed schedule is a separate monthly EventBridge Scheduler trigger (for example, 03:15 UTC on day 1) that reads the latest raw cycle and previous monthly state, writes one content-verified object under `analytics/gis-tariffs/`, and never deletes history. The existing GIS collector remains at `rate(10 minutes)`; its schedule was not changed. The separate trigger and its narrow read/write role require deployment approval.

## Provider failure behavior

Redirects (including maintenance redirects) fail `raise_for_status`; a JSON root that is not an object or has no array-valued `features` is rejected before S3 writes. No empty or malformed cycle is published. Existing fetch timeout remains 25 seconds, reserved concurrency remains 1, and EventBridge remains configured for the existing bounded retry policy.

## Deployment plan (not executed)

1. Run the focused tests and `cfn-lint` locally.
2. Build a version-pinned Lambda zip including `handler.py` and `tariff_reconciliation.py`; publish it only after owner approval.
3. Create a CloudFormation change set for the collector's v2 prefix permissions and the data lake's additional v2 Glue table. Keep production and validation schedules disabled during the update.
4. With approval, run one isolated validation-prefix cycle and verify raw/Parquet checksums, all expected tariff columns, occupancy parity, and manifest version references.
5. Reprocess selected historical cycles from their exact existing raw versions into v2, in bounded batches, after approval. Do not alter v1 objects.
6. Add the separately scheduled monthly reconciliation only after its state read, immutable write, retry/idempotency, and retention behavior are reviewed. Keep the collector at 600 seconds.
7. Enable production collection only through the existing owner-controlled cutover; no deploy or schedule enablement occurred in A14.
