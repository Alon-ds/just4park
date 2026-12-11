# Tariff hourly estimate audit — 2026-12-11

## Scope and method

The supplied review JSON contains 94 lot records but no hourly rate grid. A separate copy now includes 24 estimated prices per lot for a one-hour stay beginning in each Asia/Jerusalem clock hour. Explicit numeric rates and source summaries are expanded into hourly estimates. For records without numeric rates, the amount is estimated from nearby numeric lot IDs. The explicit-free candidates are excluded when interpolating the signage-only `tlv_2037` record, so a missing price is not converted to an apparent free rate.

These values are estimates only. They do not establish actual operator prices, operating hours, weekend/holiday applicability, eligibility, or entry/exit billing behavior. They are not importable tariff rules. The source JSON remains unchanged and `apply_allowed` remains false.

## Coverage

- Review records: 94
- Hour slots per record: 24
- Hour slots populated: 2,256
- Missing hour slots in the generated comparison grid: 0
- Records using neighbor-lot interpolation: 2
- Verified tariffs created: 0
- Shared or production database writes: 0

## Files

- Completed estimates: `/Users/alon/Downloads/just4park_tariff_review_94(2)_completed_estimates.json`
- Machine report: `tariff_hourly_estimates_94_2026-12-11.json`
- CSV report: `tariff_hourly_estimates_94_2026-12-11.csv`
- Staged unverified records: `tariff_staging_batch_94_2026-12-11.json`

## Important limitation

A complete grid of estimated one-hour comparison values is not equivalent to a complete verified tariff dataset. Native billing rules remain authoritative; review-derived prices must not be used for quote calculation or imported as verified rules.

## Existing pricing coverage context

The December 10 repository coverage audit contains 145 inventory rows, including all 94 supplied GIS lot IDs. In its staged simulation, at least one scenario has a price for 74/94 unique lots, compared with 45/94 in the current baseline. Across the audit's nine scenarios, priced counts move from day 30/60/120/180: 45 each to 74 each; evening 120: 40 to 69; cross-boundary 120: 32 to 61; overnight 360: 39 to 68; Friday 120: 30 to 59; Saturday 120: 23 to 52. These are historical audited simulation counts, not a live database result.

## Verification and status

- Pure pricing, normalization, contract, and non-database import tests: 96 passed, 9 database-backed tests deselected.
- Full targeted run: the same 96 passed; 9 database-backed tests could not connect to the isolated PostgreSQL target at `localhost:5433`.
- No import was applied. No shared RDS writes, migration, push, merge, or deployment occurred.
- Acceptance: AMBER. The hourly table is complete as an estimate grid; evidence verification and database-backed idempotency/rollback acceptance remain blocked.
