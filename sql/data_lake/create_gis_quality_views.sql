CREATE OR REPLACE VIEW just4park_gis_lake.gis_silver_legacy_observations AS
WITH copy_rows AS (
    SELECT split(line, chr(9)) AS c
    FROM just4park_gis_lake.gis_bronze_legacy_sql_copy_lines
    WHERE cardinality(split(line, chr(9))) = 8
)
SELECT
    try_cast(nullif(c[1], concat(chr(92), 'N')) AS BIGINT) AS observation_id,
    nullif(c[2], concat(chr(92), 'N')) AS lot_id,
    CAST(from_iso8601_timestamp(nullif(c[3], concat(chr(92), 'N'))) AS TIMESTAMP) AS observed_at,
    CAST(from_iso8601_timestamp(nullif(c[4], concat(chr(92), 'N'))) AS TIMESTAMP) AS fetched_at,
    upper(nullif(c[5], concat(chr(92), 'N'))) AS status,
    try_cast(nullif(c[6], concat(chr(92), 'N')) AS DOUBLE) AS confidence,
    nullif(c[7], concat(chr(92), 'N')) AS source,
    try_cast(nullif(c[8], concat(chr(92), 'N')) AS BIGINT) AS free_spots,
    CAST(NULL AS VARCHAR) AS collection_cycle_id,
    CAST(NULL AS TIMESTAMP) AS scheduled_at
FROM copy_rows
UNION ALL
SELECT
    try_cast(id AS BIGINT),
    nullif(lot_id, concat(chr(92), 'N')),
    CAST(from_iso8601_timestamp(nullif(observed_at, concat(chr(92), 'N'))) AS TIMESTAMP),
    CAST(from_iso8601_timestamp(nullif(fetched_at, concat(chr(92), 'N'))) AS TIMESTAMP),
    upper(nullif(status, concat(chr(92), 'N'))),
    try_cast(nullif(confidence, concat(chr(92), 'N')) AS DOUBLE),
    nullif(source, concat(chr(92), 'N')),
    try_cast(nullif(free_spots, concat(chr(92), 'N')) AS BIGINT),
    CAST(NULL AS VARCHAR),
    CAST(NULL AS TIMESTAMP)
FROM just4park_gis_lake.gis_bronze_legacy_csv_snapshots
UNION ALL
SELECT
    observation_id,
    lot_id,
    observed_at,
    fetched_at,
    upper(status),
    confidence,
    source,
    free_spots,
    collection_cycle_id,
    CAST(NULL AS TIMESTAMP)
FROM (
    SELECT id AS observation_id, lot_id, observed_at, fetched_at, status, confidence, source, free_spots, collection_cycle_id
    FROM just4park_gis_lake.gis_bronze_legacy_gap_parquet
);

CREATE OR REPLACE VIEW just4park_gis_lake.gis_silver_all_observations AS
SELECT
    observation_id,
    lot_id,
    observed_at,
    fetched_at,
    status,
    confidence,
    source,
    free_spots,
    collection_cycle_id,
    scheduled_at,
    'legacy_export' AS dataset_source
FROM just4park_gis_lake.gis_silver_legacy_observations
UNION ALL
SELECT
    CAST(NULL AS BIGINT) AS observation_id,
    lot_source_id AS lot_id,
    observed_at,
    fetched_at,
    upper(coalesce(nullif(occupancy_status, ''), nullif(status, ''), 'UNKNOWN')) AS status,
    CAST(NULL AS DOUBLE) AS confidence,
    source,
    CAST(NULL AS BIGINT) AS free_spots,
    collection_cycle_id,
    scheduled_at,
    'gis_cycle_parquet' AS dataset_source
FROM just4park_gis_lake.gis_silver_occupancy_cycles;

CREATE OR REPLACE VIEW just4park_gis_lake.gis_gold_daily_occupancy_statistics AS
SELECT
    CAST(coalesce(observed_at, fetched_at) AS DATE) AS observation_date,
    lot_id,
    max(source) AS source,
    count(*) AS observation_count,
    count_if(status = 'AVAILABLE') AS available_observations,
    count_if(status = 'LIMITED') AS limited_observations,
    count_if(status = 'FULL') AS full_observations,
    count_if(status = 'CLOSED') AS closed_observations,
    count_if(status = 'UNKNOWN' OR status IS NULL) AS unknown_observations,
    min(observed_at) AS first_observed_at,
    max(observed_at) AS last_observed_at,
    max(fetched_at) AS last_fetched_at
FROM just4park_gis_lake.gis_silver_all_observations
GROUP BY CAST(coalesce(observed_at, fetched_at) AS DATE), lot_id;

CREATE OR REPLACE VIEW just4park_gis_lake.gis_cycle_quality AS
WITH per_cycle AS (
    SELECT
        collection_cycle_id,
        min(scheduled_at) AS scheduled_at,
        max(fetched_at) AS fetched_at,
        count(*) AS archived_observation_count,
        count(DISTINCT lot_source_id) AS unique_lot_count,
        count(*) - count(DISTINCT lot_source_id) AS duplicate_lot_row_count,
        count_if(coalesce(nullif(occupancy_status, ''), nullif(status, ''), 'UNKNOWN') = 'UNKNOWN') AS unknown_count,
        count_if(lot_source_id IS NULL OR trim(lot_source_id) = '') AS missing_lot_id_count,
        count_if(scheduled_at IS NULL OR fetched_at IS NULL) AS missing_timestamp_count,
        min(year) AS year,
        min(month) AS month,
        min(day) AS day
    FROM just4park_gis_lake.gis_silver_occupancy_cycles
    WHERE collection_cycle_id IS NOT NULL
    GROUP BY collection_cycle_id
),
sequenced AS (
    SELECT
        *,
        lag(scheduled_at) OVER (ORDER BY scheduled_at) AS previous_scheduled_at
    FROM per_cycle
)
SELECT
    collection_cycle_id,
    scheduled_at,
    fetched_at,
    year,
    month,
    day,
    archived_observation_count,
    unique_lot_count,
    duplicate_lot_row_count,
    unknown_count,
    CAST(unknown_count AS DOUBLE) / nullif(archived_observation_count, 0) AS unknown_rate,
    missing_lot_id_count,
    missing_timestamp_count,
    CASE
        WHEN previous_scheduled_at IS NULL THEN 0
        WHEN date_diff('second', previous_scheduled_at, scheduled_at) <= 600 THEN 0
        ELSE greatest(CAST(floor(date_diff('second', previous_scheduled_at, scheduled_at) / 600.0) AS BIGINT) - 1, 0)
    END AS missing_cycle_estimate
FROM sequenced;

CREATE OR REPLACE VIEW just4park_gis_lake.daily_gis_quality AS
SELECT
    CAST(scheduled_at AS DATE) AS collection_date,
    count(*) AS observed_cycles,
    sum(missing_cycle_estimate) AS estimated_missing_cycles,
    sum(archived_observation_count) AS archived_observations,
    min(unique_lot_count) AS minimum_lots_per_cycle,
    max(unique_lot_count) AS maximum_lots_per_cycle,
    sum(duplicate_lot_row_count) AS duplicate_lot_rows,
    sum(unknown_count) AS unknown_observations,
    CAST(sum(unknown_count) AS DOUBLE) / nullif(sum(archived_observation_count), 0) AS unknown_rate,
    sum(missing_lot_id_count) AS missing_lot_ids,
    sum(missing_timestamp_count) AS missing_timestamps,
    min(scheduled_at) AS first_scheduled_at,
    max(scheduled_at) AS last_scheduled_at,
    max(fetched_at) AS latest_fetched_at
FROM just4park_gis_lake.gis_cycle_quality
GROUP BY CAST(scheduled_at AS DATE);
