# Checkpoint 12A — Parking prediction quality

Date: 2026-12-11 (Asia/Jerusalem)  
Branch: `devloper`  
Model artifact reviewed: `parking-availability-v1/1.0.0/parking-v1.json` (S3 SHA-256 `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`); artifact left unchanged.

## Result

The observed Bograshov AVAILABLE result is reproducible in the 2026-12-09 historical checkpoint record, but it was not reproduced by the live Friday Search V2 API. The historical request had an ETA of 53.165746 minutes and rounded to a 50-minute model horizon. Its current occupancy input was stale, so the V1 code dropped current occupancy and used the historical estimate. That estimate treated 210 correlated observations from four weekdays as 210 effective samples; all 210 were AVAILABLE. With a Beta(1,1) prior this produced 211/212 = 0.995283 and AVAILABLE.

On the live local website on Friday 2026-12-11, the same lot was currently AVAILABLE, but its future prediction was UNKNOWN. Search V2 returned `insufficient weekend history; Friday/Saturday is not inferred from workdays`, null probability, `validated_for_production=false`. This is the scientifically safer behavior for Friday. Current occupancy is not presented as a validated future prediction in the frontend.

## Trace and root cause

- The arrival time was explicitly set by the Search V2 request. No origin or route provider was used (`routing_enabled=false`), so this case did not have a route-derived ETA.
- Historical rounding in [`v1.py`](../../services/prediction_service/v1.py#L123): nearest 10 minutes, half up. Exact 0–<5 maps to 0; 5–<15 maps to 10; 15–<25 maps to 20. This creates a material five-minute discontinuity between immediate-current-status and history/transition prediction paths.
- The current-status special case is in [`v1.py`](../../services/prediction_service/v1.py#L455): fresh AVAILABLE/LIMITED at rounded horizon 0 yields probability 1; FULL yields 0; other states abstain. It is explicitly labeled an immediate current-status path, not a future transition forecast. Freshness checks fetch time and source, but do not require a non-null observation timestamp.
- Historical rows are filtered for AS-OF validity in [`v1.py`](../../services/prediction_service/v1.py#L194): observed ≤ fetched ≤ issue time. Weekend cohorts are not inferred from workdays.
- Evidence gates are in [`v1.py`](../../services/prediction_service/v1.py#L252). The estimator reports `effective_sample_size=float(n)` at line 315. Because the estimator does not reduce effective N for repeated observations close together in time, serial dependence is the principal statistical defect. Bograshov's 210 rows came from four local dates, with no weekend support; all 189 adjacent within-day observation pairs 10–15 minutes apart had the same status.
- Stale current evidence is dropped in [`v1.py`](../../services/prediction_service/v1.py#L455), after which the historical/transition weights are renormalized. That is how a stale AVAILABLE snapshot cannot rescue a forecast, but the 2026-12-09 historical estimate still passed the existing sample/day gates.
- Search V2 computes an explicit arrival target in [`lots.py`](../../services/public_lots_service/routes/lots.py#L514) and maps prediction fields to the response around lines 751–809.
- Frontend map markers use current occupancy unless there is a production validated forecast; the future label is gated in [`SearchPage.tsx`](../../frontend/src/pages/SearchPage.tsx#L799). The result card displays current occupancy separately in [`RecommendedLotCard.tsx`](../../frontend/src/components/RecommendedLotCard.tsx#L94), and displays prediction reasons around lines 139–159.

The active local API runtime and checked-out source do not fully agree on horizon behavior. For the live request at 13:51:34Z, API reported exact/integer horizon 7 and model horizon 10. Checked-out `serving.py` accepts only horizons within 0.5 minute of a registered horizon (`_nearest_supported_horizon`, line 99). Treat runtime values as observed API evidence, not proof that the current backend container runs this checkout's source.

## Live website evidence

Actual Search V2 API request to `http://127.0.0.1:5199/api/lots/v1/lots/search/v2` returned HTTP 200. Destination was Dizengoff Square (32.0777, 34.7745); target arrival 13:59:00Z; request issued 13:51:34.318Z; radius 800m; no routing provider.

| Lot | Current occupancy | Future forecast | Reason |
|---|---|---|---|
| Tel Nordau (`tlv_11`) | AVAILABLE, live, observed 13:42:51.343Z, not stale | UNKNOWN, no probability, 7.14m exact / 10m model bucket, not production validated | Insufficient weekend history |
| Bograshov (`tlv_17`) | AVAILABLE, live, observed 13:42:51.390Z, not stale | UNKNOWN, no probability, 7.14m exact / 10m model bucket, not production validated | Insufficient weekend history |
| Sapir (`tlv_2007`) | UNKNOWN, live, observed 13:42:51.577Z, not stale | See full response evidence | Insufficient weekend history |

Evidence files: [API response](prediction-v1-checkpoint-12a-api-evidence.json) and [local website screenshot](prediction-v1-checkpoint-12a-local-site.png). The screenshot shows current status and future prediction in separate fields.

## Historical dataset inventory and coverage

The newest approved consolidated analysis objects reviewed in `just4park-data-prod` were the V2 manifest (`training/sha256/0d3810449621b95880c4eb3925de592da9cac9bb9be18bcd1707c414414269d7/prediction_v3_consolidated_manifest.json`) and dataset (`training/sha256/bb56853abffb3603dc38b699887982eb58235e54d6d9bdbc45085d1e8ba3373c/prediction_v3_consolidated_analysis.csv`). The manifest reports 168,736 raw rows, 37,812 logical observation identities, 40,608 exact duplicate rows, 21,426 AS-OF eligible rows, 20,564 candidate labeled rows, and 11,277 training eligible rows. It reports 16,386 records with unverified provenance and zero independently verified records. The training eligible observations span only 2026-11-30 through 2026-12-03 and have zero weekend observations.

The V1 artifact itself is based on dataset digest `a06628d913bd8ee3ad4ee8801d7b1c7dedc19f94d3941b9fcc9db8da0555e093`; it contains 11,277 observations across 54 supported lots. The latest consolidated manifest and artifact identify the same 11,277 training-eligible records, but they do not provide independent provider verification.

Coverage summary for the 54 eligible lots: each has 210 unique training observations, four distinct local dates, and zero weekend dates/observations. Per-lot names and IDs are embedded in the artifact's `supported_lots`. Bograshov (`tlv_17`) has 210 AVAILABLE labels. Tel Nordau (`tlv_11`) has 180 AVAILABLE and 30 FULL labels. Sapir (`tlv_2007`) is not among the 54 supported training lots, so no training coverage is claimed for it. Exact duplicate keys `(lot_id, observed_at, fetched_at)` in the artifact: zero. The raw source nevertheless contains 40,608 exact duplicate rows before consolidation.

The per-lot detailed coverage CSV and the requested 48-hour rolling research grid were not created or uploaded. Athena has no configured result output location and no Just4Park Glue database/workgroup was found. No persistent historical dataset download was made. An approved research upload was not completed; therefore no S3 grid key is claimed.

## Horizon, status, and observation edge cases

The horizon sweep from 0 through 15 minutes should be interpreted with the source rules above: integer minute horizons 0–4 use the immediate path; 5–14 round to 10; 15 rounds to 20. A reliable boundary behavior comparison at exactly 4.999/5.000/14.999/15.000, and a full AVAILABLE/LIMITED/FULL/UNKNOWN/CLOSED × stale/future/missing timestamp matrix, was not executed as a standalone reproducible suite in this pass. The existing model tests passed, but they do not cover all those permutations. A fresh `fetched_at` with a missing `observed_at` is a code-path risk because freshness does not require `current_observed_at`; it should abstain or expose an explicit unknown observation age.

AS-OF source checks require `observed_at <= fetched_at <= issue_at`; future-dated historical rows are excluded. Duplicate timestamps should be collapsed before any uncertainty calculation. In the current artifact, exact observation keys are unique after consolidation, but close-in-time repeated rows remain strongly dependent. A chronological holdout by date is necessary; random row-level splits would leak within-day persistence across train and test.

## Status matrix

| Case | UI/API status | Assessment |
|---|---|---|
| Current AVAILABLE, historical Friday future | UNKNOWN forecast; AVAILABLE current | GREEN: appropriately separated and abstained |
| Historical Bograshov forecast on a supported weekday | AVAILABLE, 0.995283 posterior | RED: false precision from correlated four-day evidence |
| LIMITED | Implemented at current immediate path; full matrix not executed | EMPTY: no dedicated checkpoint evidence |
| FULL | Implemented at current immediate path; full matrix not executed | EMPTY: no dedicated checkpoint evidence |
| UNKNOWN | Immediate path abstains | GREEN in live Sapir current-status rendering; future matrix incomplete |
| CLOSED | Full matrix not executed | EMPTY |
| Stale current row | Excluded by age/source checks | GREEN behavior in source; standalone permutations incomplete |
| Future/missing observation time | History AS-OF filtered; current missing-observed timestamp not gated | RED: missing timestamp path needs validation |

## Verification

- `uv run pytest -q tests/prediction_service` — **209 passed**.
- `uv run pytest -q tests/shared/test_search_v2_contract.py` — **16 passed**.
- `uv run pytest -q tests/public_lots_service/test_search_v2_endpoint.py tests/shared/test_search_v2_contract.py` — **29 passed, 26 errors**; DB-backed fixtures refused to run because `JUST4PARK_DATABASE_CLASS=test` and approved isolated DB identity were not configured. No environment override was used.
- From `frontend/`: `npm test` — **40 files, 327 tests passed**.
- From `frontend/`: `PLAYWRIGHT_BASE_URL=http://127.0.0.1:5199 npm run test:e2e -- --project=chromium` — **75 passed, 4 failed, 6 skipped**. Search V2 card/status/current-occupancy cases passed. Failures: Appeals local bridge launch, host page heading mismatch, login button selector strictness, and pending destination fixture. This command ran against the actual local site.
- Direct local API Search V2: **HTTP 200**; evidence linked above.

## Recommendations

1. Keep minimum sample/day thresholds. Replace nominal row-count confidence with date-blocked effective sample size or a hierarchical time-series uncertainty estimate; report both row count and independent-day count.
2. Use rolling-origin validation with whole dates held out. Report Brier score/log loss, calibration, coverage, and status confusion matrix per lot and horizon. Do not infer weekend behavior without weekend data.
3. Keep the five-minute rounding boundary out of the user-facing decision rule: calculate the current status path separately and make its label explicitly “current,” while future forecasts use a continuous or clearly bucketed horizon with no probability jump caused solely by rounding.
4. Require both `observed_at` and `fetched_at` for a current-state contribution; reject timestamps later than issue time and expose the observation age.
5. Add tests for every state × freshness × timestamp combination and exact values just below/at/above 5 and 15 minutes. Do not change model weights until those comparative validation results exist.

## Pre-existing working-tree changes

Before this investigation, the checkout already had modified Appeals source/tests/screenshots. Those files were not changed by this checkpoint. This audit and its requested API/screenshot evidence are new files.
