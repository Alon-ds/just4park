# Local Occupancy Data Audit — 2026-12-06

Read-only audit of the local `just4park` database on PostgreSQL port 5433. This report uses the existing prediction validation pipeline and direct read-only SQL. No data was changed.

## Snapshot summary

| Metric | Result |
| --- | ---: |
| Raw occupancy snapshot rows | 105,844 |
| Unique `(lot_id, observed_at, source, status)` observations | 25,344 |
| Duplicate rows by that key | 80,500 |
| Distinct `(lot_id, observed_at)` keys | 25,344 |
| Facilities in inventory | 94 |
| Facilities with observations | 94 |
| Facilities with at least one usable availability label | 55 |
| Facilities remaining unknown in the audit pipeline | 39 |
| Conflicting provider statuses for one observation key | 0 |
| Rejected future or invalid timestamps/statuses | 0 |
| Snapshot source values | 105,844 `live` |

Status counts across raw rows: UNKNOWN 44,222; AVAILABLE 50,561; LIMITED 3,598; FULL 6,264; CLOSED 1,199. These are historical rows, not independent samples; duplicate collapse reduces the observation count substantially.

## Time coverage and collection gaps

- `observed_at`: 2026-11-30 09:43:32.637 UTC through 2026-12-06 00:48:48.078 UTC.
- `fetched_at`: 2026-11-30 09:44:49.923 UTC through 2026-12-06 00:48:48.078 UTC.
- Seven UTC dates and all seven weekday types are represented. Friday (Dec 4) and Saturday (Dec 5) have observations; this does not satisfy the duration requirement.
- All 24 Asia/Jerusalem hour bins occur at least once.
- Median consecutive unique observed-time interval per lot: 600.1 seconds.
- Maximum consecutive interval per lot: 109,944 seconds (about 30.5 hours).
- 1,408 consecutive per-lot intervals exceed one hour.
- The pipeline's occupied slot coverage is 3,069 / 5,356 = 57.3%.
- Latest database row age at the audit query was about 7 minutes on average.

## Comparison with December 3 research snapshot

The historical report listed 90,334 rows, 21,426 unique observations, 68,908 duplicates, 94 lots, 55 known-status lots, 39 without known status, and a 988-minute maximum gap. Current rows and unique observations have grown, while lot eligibility is unchanged. The current audit sees a much larger maximum gap (about 30.5 hours) and only 57.3% occupied lot-hour slots. The December 3 figures are historical and are not substituted for this fresh run.

## Forecast release gate

**FAIL.** The documented gate requires at least 28 training days and at least 70% expected hourly coverage, alongside validated real-data splits, baseline comparison, calibration, independent review, and weekday coverage. This dataset has seven UTC dates and 57.3% occupied lot-hour slots. It does not satisfy the duration or hourly-coverage minimum. Seven weekday types are present, but that alone is insufficient. Normal production forecasts must remain disabled.

The audit's `valid_availability_observations` value of 13,644 counts distinct non-UNKNOWN statuses across all five statuses; do not interpret it as 13,644 binary availability labels without applying the target semantics (CLOSED is an operational state, not a negative parking-availability label).

## Method notes and limitations

- Deduplication is in memory and read-only. The provider identity key available in this schema is `(lot_id, observed_at, source, status)`; the current DB has no raw GIS payload or source timestamp field to independently resolve duplicate/conflicting source events.
- Collection cadence is measured from `observed_at`, not inferred from the poller's configured interval.
- UTC weekday/date coverage is reported for consistency with the existing pipeline. Israeli local date/hour use Asia/Jerusalem for the 24-hour-bin statement.
- This audit does not prove municipality source refresh cadence or data licensing suitability.
