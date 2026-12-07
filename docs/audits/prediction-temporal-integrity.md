# Prediction Temporal Integrity Audit

**Date:** 2026-12-07

## Issue Found and Fixed

The `refresh_real_stats` function in `forecast_training.py` queried observations with:
```
observed_at >= now - HISTORY_WINDOW
```
but had no upper bound. This allowed observations with timestamps after the training
cutoff (`now`) to enter training data, introducing future information leakage.

**Fix applied:** Added `observed_at <= now` to the query.

## Verified Protections

| Protection | Status | Location |
|-----------|--------|----------|
| Lower date boundary (90-day window) | Present | forecast_training.py:80 |
| Upper date boundary (training cutoff) | **Fixed** | forecast_training.py:81 |
| UNKNOWN status exclusion | Present | OCCUPANCY_VALUE dict excludes UNKNOWN |
| CLOSED status exclusion | Present | OCCUPANCY_VALUE dict excludes CLOSED |
| Sample source exclusion | Present | Query filters `source == "live"` |
| Provider deduplication | Present | DISTINCT ON (lot_id, observed_at) |
| Recency weighting negative age clamp | Present | `max(age, 0.0)` in line 97 |
| Timezone: Asia/Jerusalem | Present | LOCAL_TZ constant |

## Remaining Risks

1. **Historical provider corrections:** If the GIS provider corrects a past observation,
   the latest fetched copy wins (ORDER BY fetched_at DESC). This is acceptable if
   corrections are rare; if frequent, it could change training data retroactively.

2. **DST transitions:** The 2-hour Jerusalem UTC offset change happens in spring and fall.
   Observations near the transition could be assigned to the wrong local hour bucket.
   Current data does not span a DST boundary.

3. **Deduplication identity:** Two observations with the same lot_id and observed_at but
   different statuses are deduplicated by taking the latest fetched_at. This assumes the
   provider corrected itself. If two providers report different statuses at the same time,
   only one survives.
