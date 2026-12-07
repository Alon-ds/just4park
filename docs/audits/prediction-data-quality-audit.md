# Prediction Data Quality Audit

**Date:** 2026-12-07
**Database:** just4park (PostgreSQL 16, port 5433)
**Branch:** claude/search-prediction-pricing

## Summary

| Metric | Value |
|--------|-------|
| Total occupancy records | 28,955 |
| Unique (lot_id, observed_at, status) | 27,575 |
| Duplicate records | 1,380 (4.8%) |
| Total parking lots observed | 145 |
| Lots with valid (non-UNKNOWN/CLOSED) observations | 54 |
| Lots permanently UNKNOWN | 91 |
| Earliest observation | 2026-11-30 09:43 UTC |
| Latest observation | 2026-12-07 15:02 UTC |
| Distinct calendar days (Asia/Jerusalem) | 5 |
| Weekday types covered | 4 (Mon=1, Tue=2, Wed=3, Thu=4) |
| **Missing weekdays** | **Friday, Saturday, Sunday** |
| Data sources | 1 (live GIS only) |
| Hourly slot coverage (valid lots) | 34.5% |
| Max observation gap | ~81 hours |

## Previously Reported vs Actual

| Metric | Previously Reported | Actual |
|--------|-------------------|--------|
| History days | 7 | 5 distinct days |
| Hourly coverage | 57.3% | 34.5% |

The discrepancy is explained by counting calendar range (Nov 30 - Dec 7 = 8 days)
vs actual distinct observation dates (5 days with gaps).

## Status Distribution

| Status | Count | Percentage |
|--------|-------|-----------|
| AVAILABLE | 13,626 | 47.1% |
| UNKNOWN | 12,176 | 42.1% |
| FULL | 1,781 | 6.2% |
| LIMITED | 1,054 | 3.6% |
| CLOSED | 318 | 1.1% |

## Coverage by Date

| Date | Observations | Lots |
|------|-------------|------|
| 2026-11-30 | 3,478 | 94 |
| 2026-12-01 | 4,982 | 94 |
| 2026-12-02 | 8,178 | 94 |
| 2026-12-03 | 3,666 | 94 |
| 2026-12-07 | 8,651 | 145 |

**Missing dates:** 2026-12-04 through 2026-12-06 (no observations).

## Coverage by Weekday

| Day | Observations | Lots |
|-----|-------------|------|
| Monday (1) | 12,129 | 145 |
| Tuesday (2) | 4,982 | 94 |
| Wednesday (3) | 8,178 | 94 |
| Thursday (4) | 3,666 | 94 |

**Missing:** Friday (5), Saturday (6), Sunday (0).

## Lot Eligibility

See `prediction-lot-eligibility.csv` for per-lot details.

| Eligibility Level | Count | Criteria |
|-------------------|-------|----------|
| experimental_forecast | 54 | >=20 valid obs, >=3 days, >=3 weekday types |
| categorical_only | 0 | >=3 valid obs but insufficient coverage |
| insufficient | 91 | <3 valid obs (all UNKNOWN) |

## Production Readiness Assessment

**NOT PRODUCTION READY.** The data fails multiple release gate requirements:

1. **Missing weekday types:** Only 4 of 7 required weekdays covered. Friday/Saturday/Sunday
   have zero observations. Weekend parking patterns differ fundamentally from weekdays.
2. **Insufficient independent days:** 5 days vs 28 required.
3. **Hourly coverage:** 34.5% vs 70% required.
4. **No temporal independence:** Observations from adjacent GIS polls are correlated,
   reducing effective sample size below the raw count.
5. **Single source:** All data from one GIS provider, no cross-validation possible.

## Recommendations

1. **Continue data collection** for at least 4 more weeks to cover all weekdays and build
   independent observation days.
2. **Experimental forecasts only:** Current data supports categorical predictions
   (AVAILABLE/LIMITED/FULL) with explicit uncertainty for the 54 valid lots,
   weekday-hours that have observations.
3. **Shadow evaluation:** Begin shadow predictions now to accumulate evaluation data
   alongside continued collection.
4. **Weekend gap is critical:** No parking demand model is valid without weekend data.
   Friday afternoon through Saturday night in Tel Aviv has fundamentally different patterns.

## Existing LotStat Table

| Metric | Value |
|--------|-------|
| Rows | 2,590 |
| Lots with stats | 54 |

These are the forecast bins built by `refresh_real_stats`. They cover only the 54 valid
lots and only the 4 observed weekday types.
