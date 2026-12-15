-- Run in the just4park-research workgroup. UTC dates are used for collection cycles.
SELECT
    collection_date,
    observed_cycles,
    estimated_missing_cycles,
    archived_observations,
    minimum_lots_per_cycle,
    maximum_lots_per_cycle,
    duplicate_lot_rows,
    unknown_observations,
    round(100.0 * unknown_rate, 2) AS unknown_percent,
    missing_lot_ids,
    missing_timestamps,
    first_scheduled_at,
    last_scheduled_at,
    latest_fetched_at
FROM just4park_gis_lake.daily_gis_quality
WHERE collection_date = DATE '2026-12-10';

-- Historical completeness check. The current expected local archive is 12,602 rows;
-- new cloud cycles are additional and remain in the same authoritative S3 lake.
SELECT
    dataset_source,
    count(*) AS observations,
    count(DISTINCT collection_cycle_id) AS cycles,
    count_if(status = 'UNKNOWN') AS unknown_observations,
    min(fetched_at) AS first_fetched_at,
    max(fetched_at) AS last_fetched_at
FROM just4park_gis_lake.gis_silver_all_observations
GROUP BY dataset_source
ORDER BY dataset_source;

-- Example time-aware research slice. Keep the target horizon outside the feature window.
-- The returned rows carry both observed_at and fetched_at; do not use later observations
-- as features for an earlier prediction cutoff.
SELECT lot_id, observed_at, fetched_at, status, confidence, source, collection_cycle_id
FROM just4park_gis_lake.gis_silver_all_observations
WHERE fetched_at >= TIMESTAMP '2026-12-01 00:00:00'
  AND fetched_at < TIMESTAMP '2026-12-02 00:00:00'
ORDER BY fetched_at, lot_id;
