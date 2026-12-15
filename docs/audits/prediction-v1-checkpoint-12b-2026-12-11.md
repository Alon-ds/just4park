# Checkpoint 12B — Parking prediction data and statistical validation

Date: 2026-12-11 (Asia/Jerusalem)  
Branch: `devloper`  
Objective: full-cloud historical data audit, temporal validation and research-only 48-hour forecast.  
Model artifact: `parking-availability-v1/1.0.0/parking-v1.json`, SHA-256 `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`; unchanged.

## Decision summary

**RED for scientific reliability of a numeric future forecast at Bograshov; GREEN for the current local Friday API behavior, which abstains on an unsupported weekend target.** The 12A checkpoint reproduced the weekday prediction: the Bograshov historical row group contained 210 eligible AVAILABLE labels across four weekday dates; Beta(1,1) smoothing gave 211/212 = 0.995283. The count is repeated, temporally dependent observations, not 210 independent trials. In the complete v2 analysis file the lot has 210 training-eligible rows across four dates, all positive, no weekend support, and a constant binary series, so autocorrelation-adjusted ESS and a data-based interval are not identifiable. The production artifact and thresholds were not changed.

The live website and Search V2 API evidence from 12A show current Bograshov AVAILABLE while future Friday arrival is UNKNOWN with null probability and reason `insufficient weekend history; Friday/Saturday is not inferred from workdays`. The UI shows current occupancy separately from future prediction. See [12A audit](prediction-v1-checkpoint-12a-2026-12-11.md), [API evidence](prediction-v1-checkpoint-12a-api-evidence.json) and [local screenshot](prediction-v1-checkpoint-12a-local-site.png).

## Prediction trace and confirmed code paths

- The 12A historical reproduction had a candidate ETA of 53.165746 minutes and rounded horizon 50. It was an explicit Search V2 arrival target, not a route-derived ETA (`routing_enabled=false`).
- `round_horizon_minutes` uses nearest 10 minutes, half upward: `10 * floor((h + 5) / 10)` ([v1.py:123](../../services/prediction_service/v1.py#L123)). Thus 0–<5 maps to 0, 5–<15 to 10 and 15–<25 to 20. At rounded zero, fresh current AVAILABLE/LIMITED maps to 1 and FULL to 0; otherwise immediate prediction abstains ([v1.py:455](../../services/prediction_service/v1.py#L455)). At rounded 10+, the future/history branch is used ([v1.py:479](../../services/prediction_service/v1.py#L479)). This makes the five-minute boundary a discontinuity in the prediction semantics.
- Historical inputs are AS-OF filtered, then a local date/time cohort is selected ([v1.py:194](../../services/prediction_service/v1.py#L194), [v1.py:255](../../services/prediction_service/v1.py#L255)). Weekday evidence is intentionally not borrowed for Friday/Saturday. However, the estimator reports `effective_sample_size=float(n)` ([v1.py:311](../../services/prediction_service/v1.py#L311)), so the current value is nominal row count and does not correct serial dependence.
- Current freshness currently requires live/cv source and a recent `fetched_at` but does not require `observed_at` ([v1.py:445](../../services/prediction_service/v1.py#L445)). It also does not reject future `observed_at` in the immediate status branch. `current_is_stale` is not a parameter to `predict_v1`; the downstream transition can therefore still contribute if caller-provided transition evidence is present.
- Search V2 maps the service result to current and forecast fields separately ([lots.py:743](../../services/public_lots_service/routes/lots.py#L743), [lots.py:771](../../services/public_lots_service/routes/lots.py#L771)). The result card separates current occupancy from forecast ([RecommendedLotCard.tsx:94](../../frontend/src/components/RecommendedLotCard.tsx#L94)); the search map uses current status unless the forecast is validated for production ([SearchPage.tsx:799](../../frontend/src/pages/SearchPage.tsx#L799)).

## Historical S3 inventory

Inspected bucket `just4park-data-prod` in `us-east-1`; versioning is enabled. Object content was read and summarized in AWS MCP memory. Historical source objects were not persisted on the local machine. Raw rows in this report are counts, not fabricated samples.

| Source / approved artifact | Rows / unique keys | Lots | Date coverage / weekend | Notes |
|---|---:|---:|---|---|
| v2 consolidated analysis CSV, `training/sha256/bb56853abffb3603dc38b699887982eb58235e54d6d9bdbc45085d1e8ba3373c/prediction_v3_consolidated_analysis.csv` | 37,812 / 37,812 logical observation keys | 145 source lot IDs; 54 training eligible | 6 local dates, Nov 30–Dec 3 and Dec 7–8; zero Friday/Saturday rows in training | 8,655,198 bytes; SHA matches content-addressed key. Upstream raw rows 168,736; exact duplicate raw rows 40,608; conflicts 0; invalid timestamps 0; training eligible 11,277; feature eligible 21,426; candidate-labeled 20,564. |
| v2 manifest, `training/sha256/0d3810449621b95880c4eb3925de592da9cac9bb9be18bcd1707c414414269d7/prediction_v3_consolidated_manifest.json` | — | — | — | Latest approved manifest. Independent provenance verified: 0; manifest-declared real GIS 21,426; provenance unverified 16,386; synthetic 0; unknown/closed 17,248. |
| v1 consolidated CSV, `training/sha256/a06628d913bd8ee3ad4ee8801d7b1c7dedc19f94d3941b9fcc9db8da0555e093/prediction_v3_consolidated_analysis.csv` | 37,812 / 37,812 | 145; 54 eligible | 6 local dates (7 UTC date labels); no Friday/Saturday training | 8,089,267 bytes; content hash matches key; same training rows/counts as v2, with older schema. |
| `eligible_source_rows.csv`, `training/sha256/1d5fa010ad11064b83a8a70f56714fa01c873cc31457d216ceb940cc619fe278/eligible_source_rows.csv` | 90,334 / 90,334 | 94 | Nov 30–Dec 3; no weekend | 35,794,753 bytes; schema and hash verified in memory; all `source_type=real_gis`. Status counts: UNKNOWN 37,787; AVAILABLE 42,617; LIMITED 3,303; FULL 5,610; CLOSED 1,017. |
| `historical/observations/sha256/58ea2eaa190002b9fcea9c5e05d0464d486584af5fad3424bd7d46da483c7c8d/occupancy_live.csv.gz` | 90,334 / 90,334 | 94 | Nov 30–Dec 3; no weekend | 534,723 compressed bytes; decompressed only in memory; same counts/schema as eligible source export. |
| `historical/observations/sha256/2dbf3074cf6dd637777b11f4c1e2c2f3973a8e25c31d8d7ef21d4e500a1cb77f/active-occupancy-delta-through20261209T144550Z.csv.gz` | 4,042 / 4,042 | 94 | Dec 9 only | 29,572 compressed bytes; status counts AVAILABLE 1,707; UNKNOWN 1,761; CLOSED 43; LIMITED 174; FULL 357. |
| `historical/observations/sha256/2220e77cb9a5a4c441c9ca40d327ed90e30cca1c5bd2be3862c9f196f222c247/legacy-live-gap-through20261209T160615Z.parquet` | 658 / 658 | 94 | Dec 9 only | 5,833 bytes; Parquet schema verified; status counts UNKNOWN 301; AVAILABLE 312; FULL 32; CLOSED 7; LIMITED 6. |
| `historical/observations/sha256/082b81c8e6dd91d9d00dfb34a7300f2cd4b657dcc85596c4108d09afcd1d7cae/just4park-occupancy-20261208.sql.gz` | 37,794 occupancy snapshot rows | source table | checkpoint through Dec 8 | 264,661 compressed bytes; `public.occupancy_snapshots` COPY schema inspected. |
| `historical/observations/sha256/6ff681bd2a081b6715b42093199f4eb9c456e0ec78e9a74d836efc44a79de629/occupancy-snapshot-before-poller.sql.gz` | 4,421 occupancy snapshot rows | source table | pre-poller checkpoint | 31,409 compressed bytes; same COPY schema. |
| Latest GIS collection cycle, `analytics/gis/year=2026/month=12/day=11/collection_cycle_id=1c4296fa-a03b-55c1-8d35-1ad6d38cfee4.parquet` | 94 / 94 lot IDs | 94 | Dec 11 16:12:53Z observation time; 2 missing observation timestamps | 14,909 bytes; 20-column Parquet; SHA `49558bd5c95092d2158d7d9a0840ee18776789a67a1e0efa54d580b91883aee1`. Status counts AVAILABLE 47, FULL 6, UNKNOWN 39, LIMITED 1, CLOSED 1. Latest source state only, not training history. |

There were 213 current GIS cycle objects visible at the inventory read (Dec 9–11, versioned bucket); this is a snapshot count and collection continued during the investigation. The source catalog is not the model cohort: 145 historical source lot IDs, 94 current GIS lots, 54 V1-supported lots, and 103 nearby search candidates are different populations. The 103 count is only the local API result within the requested search radius, not the global catalog.

Per-lot report includes every one of the 145 eligible/source lots, with unique observations, distinct dates, weekend coverage, status mix, missing ten-minute intervals, row ESS, dependence diagnostics and limitations. It is stored in both CSV and Parquet form below. Training eligibility itself is 54 lots / 11,277 rows / 0 weekend dates. For all 54 eligible lots, training spans Nov 30–Dec 3; hence weekend coverage is zero for each. The full per-lot CSV/Parquet is the precise per-lot table; weekly availability profile contains 33,502 lot/time-bin rows across all observed statuses.

### Named parking lots

| Lot | Model ID | Unique total observations | Training eligible | Distinct training dates | Weekend | Evidence assessment |
|---|---|---:|---:|---:|---|---|
| Bograshov | `tlv_17` | 386 | 210 | 4 | none | 382 AVAILABLE + 4 UNKNOWN total; 210/210 training labels AVAILABLE. Binary sequence constant, so ACF/ESS/CI cannot be identified from these observations; current V1 still calls nominal ESS=210. 127 of 508 expected 10-minute intervals missing within observed sessions (25%). |
| Tel Nordau | `tlv_11` | 386 | 210 | 4 | none | All-history status mix: AVAILABLE 247, LIMITED 59, FULL 76, UNKNOWN 4. Dependence-adjusted diagnostics are heuristic: lag-1 ACF 0.8998; date-cluster ESS 24.66; ESS-Wilson interval 0.565–0.965. 127/508 expected within-session intervals missing. |
| Sapir | `tlv_2007` | 384 | 0 | 0 | none | All 384 are UNKNOWN; no eligible binary history and no model probability. |

## Temporal dependence, duplicates, AS-OF leakage and baseline comparison

- Consolidated v2 CSV has 37,812 unique `(canonical_lot_id, observed_at, fetched_at)` identities. The upstream manifest reports 40,608 exact duplicate raw rows, 0 conflicts, 0 invalid timestamps. The additional `eligible_source_rows` export has 90,334 unique observation keys. Close-spaced repeated statuses are still strongly dependent even when exact keys are unique.
- The research profile counts lag-1 autocorrelation only within adjacent training records whose fetched timestamps are no more than 15 minutes apart. Constant series have undefined ACF/ESS/interval and are reported blank, rather than treating four dates as four independent Bernoulli observations. Date-cluster estimates and intervals are diagnostic heuristics, not calibrated confidence intervals. Missing 10-minute intervals are estimated only inside observed collection sessions (gaps ≤3 hours); 12,002 of 49,242 expected intervals were missing (24.4%).
- AS-OF checks require historical observed/fetched timestamps to be at or before issue time. The holdout uses Dec 3 only; a test target is never in its own historical features. No Friday or Saturday targets can be validated from this training set. Random row splits would leak repeated same-session states and should not be used.
- Walk-forward one-step comparison holds out Dec 3 by date: training has 11,277 eligible rows / 54 lots; holdout has 1,674 labels (FULL 154, AVAILABLE 1,467, LIMITED 53, with LIMITED counted available). No Thursday weekday/time match exists, so calendar-bin baseline had 0 coverage. Metrics are exploratory: one held-out date and 1,674 serially dependent rows do not provide 1,674 independent trials.

| Baseline | Coverage | Brier (lower is better) | Log loss (lower is better) | Mean predicted | Observed |
|---|---:|---:|---:|---:|---:|
| Persistence: latest eligible status | 100% | 0.01852 | 0.63961 | 0.91219 | 0.90801 |
| Per-lot historical frequency | 100% | 0.04712 | 0.16697 | 0.88766 | 0.90801 |
| Day-of-week + 10-minute slot | 0% | unavailable | unavailable | — | — |
| Conditional transition baseline | 100% | 0.01714 | 0.06384 | 0.90161 | 0.90801 |
| Equal-weight-by-day frequency | 100% | 0.04391 | 0.17212 | 0.86976 | 0.90801 |
| Existing V1 formula, reproduced on AS-OF rows | 100% | 0.02633 | 0.10631 | — | 0.90801 |

These metrics do not justify changing weights: the set contains only one chronological holdout date, and persistence/transition performance reflects high short-term state persistence. Calibration bins and raw per-lot baseline summaries are in the S3 shadow outputs. Do not interpret these as a 48-hour forecast validation.

## 48-hour research grid

The grid was generated from the exact unchanged V1 artifact and latest local API current snapshots for the 54 supported lots. Issue/as-of time: `2026-12-11T16:07:53.348180Z`; interval `[issue, issue+48h)`, 10-minute steps, 288 targets/lot, 15,552 rows. Last target is `2026-12-13T15:57:53.348180Z`. It has 5,886 supported slots (37.8472%) and 9,666 withheld slots (62.1528%), all withheld for insufficient weekend history. The 54 supported slots at horizon zero are immediate current-state values, **not validated future predictions**. Later Saturday targets are withheld; Sunday workday cohort estimates can be produced from weekday evidence but remain exploratory. No outcomes existed AS-OF issue time to evaluate this 48-hour grid.

- CSV: `s3://just4park-data-prod/forecasts/shadow/sha256/34caf6a1f1967347ea39c6413cb459e42298ba1e37595dec1cfc7ee0f314f6c6/prediction-v1-checkpoint12b-48h-grid-2026-12-11.csv` — 11,156,423 bytes, SHA verified by four range reads, 15,552 rows plus header; S3 version `g6fvpE75seInhLhilXumSfrEXnEbA6qo`.
- Valid JSON manifest: `s3://just4park-data-prod/forecasts/shadow/sha256/1fc06e2f09114ed6c158e09cdfb9c31b252ccb7214f916fd275840cdadf0e84d/prediction-v1-checkpoint12b-48h-grid-manifest-2026-12-11.json` — SHA verified by readback; records model SHA, dataset SHA, coverage and `production_enabled=false`. The first manifest upload had a trailing literal `\n`; it was preserved and superseded by this valid content-addressed copy.

## Research artifacts in approved S3 shadow storage

Bucket prefix: `s3://just4park-data-prod/forecasts/shadow/sha256/`. Full inventory CSVs contain all lots and supporting fields; they were read and summarized in the AWS MCP environment only. The final coverage CSV, ESS CSV and coverage Parquet were read back and SHA-256 verified against their content-addressed keys. The final grid was also read back in four ranges and its SHA/row count verified.

| Artifact | Key SHA-256 | Contents |
|---|---|---|
| Coverage per lot, final v2 CSV | `forecasts/shadow/sha256/15bd65c62c06b356d2121d5a65d7d8ee649f216287a6b572bc6608d1949d98b3/prediction-v1-checkpoint12b-coverage-final-v2-2026-12-11.csv` | 145 rows, 40,128 bytes |
| Coverage per lot, final v2 Parquet | `forecasts/shadow/sha256/53e8ba36089c8416aabe23a4bc433eabe0008304b543fcccea48cdb25f5dff2c/prediction-v1-checkpoint12b-coverage-final-v2-2026-12-11.parquet` | 145 rows, 15,678 bytes |
| Dependence / ESS diagnostics, final v2 CSV | `forecasts/shadow/sha256/e000f00f43c552afa10d64f78fe25a4a6502a7882b494f9ee9e86e3687604009/prediction-v1-checkpoint12b-ess-final-v2-2026-12-11.csv` | 145 rows, 22,726 bytes |
| Weekly availability profile | `cca8046fa7dcf573670f4d84fd0bedaa229a0ea659defbba01170e06ddff3971` | 33,502 lot/time bins, 1,188,103 bytes |
| Status transitions | `5132b9d578f70662f48cb6f6cc6b3d0074cf8fcebfe18124bf3ba6c80b929a40` | transition profile, 12,162 bytes |
| Status duration | `bc29d7dd1a5cea6438c0c01e5de13c7c3b32fcc81e1e7776538a5db0d9ca1626` | duration profile, 6,439 bytes |
| Baseline metrics | `4162503dfc309d6656e09ecf99bdc38c2fb2e39afdd4b144b46d578055d6bb37` | 6 rows, 1,655 bytes |
| Baseline calibration | `13b0cfc6671ea0532a60086c8a78361ccbb85a9f4b8b05ceeb88bfcd44215104` | 60 rows, 3,267 bytes |

Earlier preliminary coverage/ESS/grid exports remain versioned in S3 and were not deleted; final v2 files supersede them. The preliminary ESS treated constant Bograshov data as identifiable and should not be used.

## Reproducible defect tests

Audit-only failing tests are in [prediction-v1-checkpoint-12b-defect-tests.py](prediction-v1-checkpoint-12b-defect-tests.py); they do not alter runtime or model code. Command: `uv run pytest -q --tb=short docs/audits/prediction-v1-checkpoint-12b-defect-tests.py`.

Actual result: **6 failed, 6 passed**. Passing cases include the five current status states (`AVAILABLE`, `LIMITED`, `FULL`, `UNKNOWN`, `CLOSED`) and the 0–15 minute horizon boundary behavior. Reproduced failures:

1. Fresh fetch with missing `observed_at` returned 1.0 rather than abstaining.
2. Future-dated current observation returned 1.0 rather than abstaining.
3. Duplicating an observation changed historical `sample_count` 5→6 and posterior 0.571429→0.625.
4. Twenty repeated persistent AVAILABLE rows across four dates reported effective sample size 20 (nominal n).
5. Twenty repeated persistent FULL rows across four dates reported effective sample size 20.
6. Explicit `current_is_stale=true` did not withhold a supplied transition; returned current conditional probability 0.857143.

These are deliberately red scientific-safety tests, not fixed in this investigation, in order to leave model policy and weights unchanged.

## Status matrix

| Dimension | Status | Evidence |
|---|---|---|
| Current API/UI for Bograshov future Friday | GREEN | API returns UNKNOWN/null probability with weekend-history reason; AVAILABLE is separately current. Screenshot/API evidence in 12A. |
| Historical supported weekday Bograshov numeric forecast | RED | 0.995283 from 210 rows/four dates; no identified dependence-adjusted ESS or weekend evidence. |
| Five-minute horizon boundary | RED | 4:59 uses immediate current state; 5:00 enters rounded-10 history/transition branch. |
| AVAILABLE/LIMITED/FULL/UNKNOWN/CLOSED unit matrix | GREEN for branch mapping | All five current-state cases pass in audit-only tests; future status calibration is not thereby validated. |
| Stale flag propagation | RED | Explicit stale current flag does not prevent supplied transition contribution. |
| Missing/future current observation timestamp | RED | Both defective immediate-path cases reproduced. |
| Weekend forecast evidence | EMPTY | No Friday/Saturday training rows for any eligible lot; model abstains for unsupported weekend targets. |
| 48-hour outcome evaluation | EMPTY | Forecast window is future relative to issue time; no outcomes available AS-OF cutoff. |
| Latest GIS snapshot | GREEN as source ingestion evidence | 94 current lots, two missing observation timestamps; snapshot is not historical training evidence. |
| Baseline comparison | AMBER | One chronological holdout date; dependent rows; exploratory only. |
| Approved historical datasets | AMBER | Dataset content and manifests inspected; independent source provenance is 0, and no weekend coverage. |
| Model change / deployment | EMPTY | No weight, model artifact, branch, production mode, deployment, or AWS infrastructure changes. |

## Commands and regression evidence

- `uv run pytest -q --tb=short docs/audits/prediction-v1-checkpoint-12b-defect-tests.py` — **6 failed, 6 passed** (intentional audit failures above).
- `uv run pytest -q tests/prediction_service` — **209 passed in 86.19s**.
- `JUST4PARK_DATABASE_CLASS=test JUST4PARK_ALLOW_DESTRUCTIVE_TESTS=just4park_test uv run pytest -q tests/public_lots_service/test_search_v2_endpoint.py tests/shared/test_search_v2_contract.py` — **55 passed, 6 warnings in 14.01s**. Uses isolated local `just4park_test` DB, owner `j4p_test_runner`, no production DB; the test DB was empty before this run.
- `npm test -- --run` (from `frontend/`) — **40 files, 328 tests passed**. JSDOM intentionally logs the ErrorBoundary test's `Render failed` fixture; exit code 0.
- `PLAYWRIGHT_BASE_URL=http://127.0.0.1:5199 npm run test:e2e -- --project=chromium` — **74 passed, 5 failed, 6 skipped** against the actual active local site. Failures: accessibility setup was redirected to login, Appeals local bridge did not launch, host background test expected a stale heading, login selector matched 8 buttons, and pending-destination fixture returned no lot card. Search V2 current/forecast separation test passed. The 12A run had recorded `75 passed, 4 failed, 6 skipped`; 12B reran Chromium after the pre-existing Appeals working-tree changes.

## Recommendations

1. Preserve present minimum evidence gates. Add dependence-aware intervals with whole-date/block resampling or a hierarchical time-series model; do not replace `n` with an arbitrary count of dates.
2. Treat nominal row count and independent temporal evidence separately. Constant series must report uncertainty as unidentified rather than perfect certainty.
3. Require non-null `observed_at`, `observed_at <= fetched_at <= issue_at`, a non-stale flag, and acceptable age before using current state or transitions.
4. Keep immediate current occupancy as a distinct “now” channel. Do not let five-minute rounding change a current status into a future probability; use explicit continuous horizons or visibly separate the immediate state from forecasts.
5. Evaluate with rolling-origin, date-blocked holdouts across several weeks and weekends, compare calibration/coverage and proper scoring rules by horizon/status, and publish uncertainty plus abstention rate. Wait for that evidence before revisiting weights.

## Scope and preserved state

No branches/worktrees created; active branch remained `devloper`. Existing Appeals changes in the checkout were present before this work and were not modified. No model artifact, production mode, evidence threshold, training data, deployment, merge, IAM setting, paid service, bucket policy, or persistent local historical dataset was changed/created. Research outputs were written only under the existing S3 `forecasts/shadow/` prefix.
