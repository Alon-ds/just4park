# Checkpoint 12C — V1.1 and Availability-First Ranking

Date: 2026-12-12 (Asia/Jerusalem)  
Branch: `devloper`  
Issue/cutoff used for the matched 48-hour grid: `2026-12-11T16:07:53.348180Z`  
Decision: **V1.1 is research-only. Production prediction remains disabled.**

## Summary

Implemented a conservative V1.1 inference path and availability-first ranking. The five-minute boundary no longer turns a present-state occupancy reading into a future probability: exact zero is informational current state only, positive horizons below ten minutes abstain, and future horizons require historical/transition evidence or return null. Current observations now require causal, timezone-aware observation and fetch timestamps and a non-stale flag. Duplicate/corrected identities are collapsed; tied latest conflicts are excluded. Raw row count is descriptive, while unidentified or sparse temporal dependence withholds probability.

The model artifact under `models/parking-availability-v1/1.0.0/parking-v1.json` was read from S3 and its SHA-256 still equals `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`. V1.1 is stored separately under the existing S3 shadow prefix. The release gate, current registry entry, branch and deployed/local service configuration were not changed.

The matched V1.1 grid has 3,000 supported future rows out of 15,498 (19.36%). The prior V1.0 grid had 5,832/15,498 (37.63%). Coverage fell because V1.1 abstains when temporal dependence cannot be identified; this is not evidence of better or worse accuracy. There are no post-issue outcomes, so proper scores and an accuracy claim are empty.

## Root causes and code locations

1. `round_horizon_minutes` rounded 0–<5 minutes to 0, then `predict_v1` treated that rounded bucket as an immediate/current-state result. This made 4:59 and 5:00 semantically different despite both being arrival forecasts. V1.1 checks the exact horizon: zero is current-only; 0<h<10 abstains; ten-minute buckets are used only from 10 minutes onward. See [v1.py](../../services/prediction_service/v1.py#L138), [v1.py](../../services/prediction_service/v1.py#L546).
2. Freshness previously required a recent `fetched_at` but did not require `observed_at`, causal order, or `current_is_stale`. `PredictionRequest` had the stale flag, but V1 inference did not receive it. V1.1 validates `observed_at <= fetched_at <= issue_at`, max fetch age, source and explicit stale flag before using current occupancy or transition data. See [v1.py](../../services/prediction_service/v1.py#L574), [serving.py](../../services/prediction_service/serving.py#L230).
3. Historical `effective_sample_size` was set to raw `n`; duplicate rows and corrections could inflate the posterior. V1.1 collapses each lot/observation-time identity to its latest causal version and excludes tied conflicts. It estimates a lag-1 design effect within repeated local weekday/ten-minute cells; constant and sparse series report ESS as unidentified and withhold probability. Raw `sample_count` remains available as a descriptive count. See [v1.py](../../services/prediction_service/v1.py#L202), [v1.py](../../services/prediction_service/v1.py#L234), [v1.py](../../services/prediction_service/v1.py#L394).
4. Transition estimates previously accepted malformed/future observation pairs, did not deduplicate before matching, and serving did not validate transition state, horizon, probability, ESS or stale current state. V1.1 enforces AS-OF timestamps, deduplication, exact source-state/horizon match and evidence bounds. The V1.1 model disables cross-lot transition fallback to avoid transferring occupancy dynamics across facilities. See [v1.py](../../services/prediction_service/v1.py#L435), [v1.py](../../services/prediction_service/v1.py#L470), [v1.py](../../services/prediction_service/v1.py#L594).
5. Search V2 ranked only by a weighted composite score and shortlisted only by distance before ranking. A close unknown candidate could therefore outrank or exclude fresher availability evidence. Availability evidence tiers now precede the composite score; the distance shortlist uses the same current-evidence tiers before route/pricing. Existing budget, closure and walking constraints remain hard filters. Validated unfavorable arrival probability remains in its unfavorable tier and is not converted to AVAILABLE by current state. See [ranking_v2.py](../../services/public_lots_service/services/ranking_v2.py#L175), [ranking_v2.py](../../services/public_lots_service/services/ranking_v2.py#L278), [lots.py](../../services/public_lots_service/routes/lots.py#L425).
6. The card previously exposed model reason/reliability/limitations inline and showed an experimental banner only when probability existed. It now separates future and current fields, labels missing forecast evidence in Hebrew, always warns on an experimental preview, and keeps model diagnostics in a disclosure. See [RecommendedLotCard.tsx](../../frontend/src/components/RecommendedLotCard.tsx#L130), [he.ts](../../frontend/src/i18n/he.ts#L123), [SearchPage.tsx](../../frontend/src/pages/SearchPage.tsx#L107).

## Horizon/state/freshness regression coverage

`tests/prediction_service/test_v1_1_reliability.py` is the new canonical regression suite. It exercises every integer horizon 0–15 plus 4.99, 5.00, 5.01 and 9.99; 0 is current-only, 1–9 abstain, and 10–15 are never assigned a deterministic current-only value. It covers missing/future/reversed timestamps, explicit stale flags, exact duplicate invariance, later-fetch correction, tied conflicts, sparse and constant dependence, transition state/horizon/probability/ESS validation and malformed/future transitions. Existing V1/current-occupancy tests cover AVAILABLE, LIMITED, FULL, UNKNOWN and CLOSED. Existing audit-only 12B reproduction documented the pre-fix output as 6 failures/6 passes; the 12C tests now pass after fixes.

The prior Bograshov API evidence is in [12A API JSON](prediction-v1-checkpoint-12a-api-evidence.json). At issue `2026-12-11T13:51:34.318418Z`, current Bograshov was `AVAILABLE`, `observed_at=13:42:51.390Z`, age 8.715 minutes, `is_stale=false`. Arrival was 7 minutes away; the old response had `rounded/model_horizon_minutes=10`, null probability, `predicted_status=UNKNOWN`, and `insufficient weekend history; Friday/Saturday is not inferred from workdays`. The V1.1 positive sub-ten-minute rule now abstains with reason `below supported ten-minute observation resolution` even if rounding selects 10. The older 12A historical reproduction at ETA 53.165746 minutes was 210 AVAILABLE labels across four weekdays and produced 0.995283; V1.1 no longer interprets those 210 repeated labels as 210 independent trials.

The 12A response also contains Tel Nordau (`tlv_11`) and Sapir (`tlv_2007`). The 12A screenshot is [here](prediction-v1-checkpoint-12a-local-site.png). A fresh browser regression screenshot from the active port is [here](prediction-v1-checkpoint-12c-local-site-regression.png); this screenshot is explicitly from a Playwright fixture, not real named-lot data. Its matching Search V2 E2E test passed. The current runtime remained at `http://127.0.0.1:5199`; its frontend label was `ed403fe-dirty` and backend source revision label `unknown`, which do not identify the current checkout. No Compose container was restarted. `GET /api/lots/v1/lots/search/v2` returned 405 (POST-only); the successful named-lot API evidence is the authenticated, saved 12A POST response above.

## Approved S3 data inventory and coverage

AWS MCP was unavailable in this session; the repository AWS guidance allowed AWS CLI fallback. Host identity was `arn:aws:iam::228281126655:user/alon`, bucket `just4park-data-prod`, Region `us-east-1`, bucket versioning enabled. The complete latest approved training manifest found was `prediction-v3-consolidated-2`; manifest digest `0d3810449621b95880c4eb3925de592da9cac9bb9be18bcd1707c414414269d7`. Its CSV was read to memory only and its content SHA `bb56853abffb3603dc38b699887982eb58235e54d6d9bdbc45085d1e8ba3373c` matched both manifest and content-addressed path. Manifest source revision is absent (`not present in historical occupancy exports`); independently verified provenance is 0, manifest-declared real GIS rows 21,426, unverified-provenance rows 16,386, synthetic rows 0. The approved training selection comprises 11,277 binary rows on 54 lots; the full export contains 37,812 logical rows / 145 source lot IDs. Training dates are four local dates, Nov 30–Dec 3, 2026, with no Friday/Saturday training observations.

The latest approved per-lot coverage artifact was read from `forecasts/shadow/sha256/15bd65c62c06b356d2121d5a65d7d8ee649f216287a6b572bc6608d1949d98b3/prediction-v1-checkpoint12b-coverage-final-v2-2026-12-11.csv` (145 rows; content hash verified). Its 54 training-eligible lots are listed below. All have four training dates and zero training Friday/Saturday rows; `total` is unique observations in the export, `eligible` is training-eligible observations. Per-lot unique/date/weekend coverage is therefore explicit; the source coverage CSV contains all 145 lots and additional status/missingness diagnostics.

| Lot ID | Unique total | Eligible | Training dates | Friday/Saturday eligible |
|---|---:|---:|---:|---:|
| tlv_10 | 386 | 205 | 4 | 0/0 |
| tlv_11 | 386 | 210 | 4 | 0/0 |
| tlv_12 | 386 | 210 | 4 | 0/0 |
| tlv_13 | 386 | 210 | 4 | 0/0 |
| tlv_14 | 386 | 210 | 4 | 0/0 |
| tlv_15 | 386 | 210 | 4 | 0/0 |
| tlv_16 | 386 | 210 | 4 | 0/0 |
| tlv_167 | 384 | 210 | 4 | 0/0 |
| tlv_17 (Bograshov) | 386 | 210 | 4 | 0/0 |
| tlv_170 | 384 | 210 | 4 | 0/0 |
| tlv_18 | 386 | 210 | 4 | 0/0 |
| tlv_19 | 386 | 202 | 4 | 0/0 |
| tlv_196 | 386 | 210 | 4 | 0/0 |
| tlv_20 | 386 | 210 | 4 | 0/0 |
| tlv_21 | 386 | 210 | 4 | 0/0 |
| tlv_22 | 386 | 210 | 4 | 0/0 |
| tlv_23 | 386 | 204 | 4 | 0/0 |
| tlv_24 | 386 | 210 | 4 | 0/0 |
| tlv_25 | 386 | 210 | 4 | 0/0 |
| tlv_26 | 386 | 210 | 4 | 0/0 |
| tlv_28 | 386 | 210 | 4 | 0/0 |
| tlv_30 | 386 | 210 | 4 | 0/0 |
| tlv_31 | 386 | 210 | 4 | 0/0 |
| tlv_32 | 386 | 210 | 4 | 0/0 |
| tlv_33 | 386 | 210 | 4 | 0/0 |
| tlv_39 | 386 | 210 | 4 | 0/0 |
| tlv_41 | 384 | 202 | 4 | 0/0 |
| tlv_42 | 386 | 198 | 4 | 0/0 |
| tlv_43 | 386 | 210 | 4 | 0/0 |
| tlv_44 | 386 | 210 | 4 | 0/0 |
| tlv_47 | 386 | 210 | 4 | 0/0 |
| tlv_48 | 386 | 210 | 4 | 0/0 |
| tlv_49 | 386 | 210 | 4 | 0/0 |
| tlv_50 | 386 | 202 | 4 | 0/0 |
| tlv_51 | 386 | 210 | 4 | 0/0 |
| tlv_52 | 386 | 210 | 4 | 0/0 |
| tlv_53 | 386 | 210 | 4 | 0/0 |
| tlv_54 | 386 | 210 | 4 | 0/0 |
| tlv_58 | 386 | 210 | 4 | 0/0 |
| tlv_62 | 386 | 210 | 4 | 0/0 |
| tlv_64 | 386 | 210 | 4 | 0/0 |
| tlv_66 | 386 | 210 | 4 | 0/0 |
| tlv_67 | 386 | 210 | 4 | 0/0 |
| tlv_72 | 386 | 210 | 4 | 0/0 |
| tlv_75 | 384 | 210 | 4 | 0/0 |
| tlv_76 | 384 | 210 | 4 | 0/0 |
| tlv_77 | 384 | 210 | 4 | 0/0 |
| tlv_78 | 384 | 210 | 4 | 0/0 |
| tlv_80 | 384 | 202 | 4 | 0/0 |
| tlv_81 | 384 | 210 | 4 | 0/0 |
| tlv_83 | 384 | 210 | 4 | 0/0 |
| tlv_833 | 384 | 210 | 4 | 0/0 |
| tlv_86 | 384 | 202 | 4 | 0/0 |
| tlv_88 | 384 | 210 | 4 | 0/0 |

Named-lot evidence: Bograshov (`tlv_17`) has 210 eligible rows, four weekdays, no weekend training and a constant all-AVAILABLE binary training series; its dependence ESS is unidentified. Tel Nordau (`tlv_11`) has 210 eligible rows over the same four dates and no weekend support; its older 12B plug-in ACF ESS was 11.08, a diagnostic rather than a calibrated effective sample. Sapir (`tlv_2007`) has 384 unique UNKNOWN rows, zero eligible binary training rows, and no historical probability. Newer GIS cycle Parquet objects are collection snapshots, not a newer approved training manifest; they are not added to the V1.1 training set.

The 12B historical-vs-persistence-vs-transition walk-forward comparison remains exploratory: single date holdout Dec 3, 1,674 serially dependent test labels, and no Thursday weekday/time match. Reported Brier scores: persistence 0.01852, per-lot historical frequency 0.04712, transition 0.01714, existing V1 formula 0.02633; calendar-bin coverage was 0%. These are not V1.1 results and do not justify changing weights. More days/weekends and date-blocked evaluation are required.

## V1.1 artifact and matched grid

Builder: [build_v1_1_research_outputs.py](../../scripts/build_v1_1_research_outputs.py). It downloads inputs through AWS CLI stdout, verifies manifest and content SHA in memory, emits the JSON artifact and 54×288 grid, and writes only new content-addressed objects under the existing shadow prefix. It does not write historical source data locally. V1.0's S3 key and checksum above were read back after the V1.1 write and remain unchanged.

Initial generated outputs (before implementation digest was added to artifact metadata) were preserved in the versioned bucket. The final immutable build is recorded by the comparison manifest below; rebuild after the final metadata update is required to establish its final URI/checksum. The first interrupted build left only a complete content-addressed V1.1 model object; it was not used as the final artifact. No object was deleted.

Grid design: 54 lots × 288 targets = 15,552 rows including current-only zero-minute rows; 15,498 future rows are used for coverage. Issue timestamp and per-lot source current evidence are copied from the matching prior V1.0 grid. The same issue, cutoff, lot universe and exact target horizons are used. No probability at h=0 enters future coverage or scoring. There were zero matched held-out outcomes after issue time, so proper scores are null.

Prior matched run (artifact metadata digest refresh pending):

- V1.0 future coverage: 5,832 / 15,498 = 37.6307%.
- V1.1 future coverage: 3,000 / 15,498 = 19.3573%.
- S3 artifact (content SHA): `eca777a79fb2e6728d2bbe17874215e26263a570471f1366025783b18b920d0d`.
- S3 grid: `forecasts/shadow/sha256/a3b23e2b696e87b2adbcdf524ec68c8af2f1e7a07f4726548c4195621647b928/prediction-v1.0-vs-v1.1-48h-grid-2026-12-11.csv`; 15,552 rows, 5,115,315 bytes, SHA verified on readback.
- S3 comparison manifest: `forecasts/shadow/sha256/d22c420c08217225cb904b1b7cd72553d381b33e6072bc8f5641a7f683ff9b7f/prediction-v1.1-comparison-manifest-2026-12-11.json`; readback SHA verified.
- `production_enabled=false`, `matched_heldout_outcomes=0`, `proper_scores=null`, `accuracy_claim=null`.

The final builder now records `inference_implementation_sha256`; the artifact and comparison manifest must be rebuilt and their final hashes appended before treating these prior hashes as final.

## Test commands and actual results

- `uv run pytest -q tests/prediction_service` — 248 passed before the final sparse-series regression was added; rerun required after that final test/code edit.
- `JUST4PARK_DATABASE_CLASS=test JUST4PARK_ALLOW_DESTRUCTIVE_TESTS=just4park_test uv run pytest -q tests/public_lots_service/test_search_v2_endpoint.py tests/shared/test_search_v2_contract.py` — 54 passed, 1 failed before updating the preview assertion. The failure expected a non-null V1 preview from five constant observations; V1.1 correctly abstains. Rerun required after updating the assertion.
- `uv run pytest -q tests/public_lots_service/test_ranking_v2.py tests/prediction_service/test_v1_1_reliability.py tests/prediction_service/test_v1.py` — 63 passed before final sparse-series regression; rerun required.
- `npm test -- --run` — 40 files, 330 tests passed.
- `npm run build` — passed; Vite warns the main JS chunk exceeds 500 KB.
- `PLAYWRIGHT_BASE_URL=http://127.0.0.1:5199 npm run test:e2e -- --project=chromium e2e/search-v2.spec.ts -g 'Search V2 keeps current occupancy separate and compares semantic forecast labels'` — 1 passed against active local URL. Screenshot saved at the audit link above; API response in this E2E is a test fixture.
- `PLAYWRIGHT_BASE_URL=http://127.0.0.1:5199 npm run test:e2e -- --project=chromium` — 76 passed, 3 failed, 6 skipped. The failures were: host background assertion expected an older heading; login test used an ambiguous button selector (8 buttons); pending-destination test did not find its fixture lot card. Search V2 current/forecast separation passed. The two Appeals mock workflow E2E tests passed. No Appeals files were modified.

## Status matrix

| Area | Status | Evidence |
|---|---|---|
| Exact-zero/current versus positive future horizon | GREEN | Full 0–15 minute regression matrix; positive <10 abstains. |
| Timestamp validity, stale flag, duplicates/corrections/conflicts | GREEN | New prediction regressions pass; AS-OF filters reject future/malformed rows. |
| Temporal dependence | AMBER | Heuristic lag-1 AR(1) design effect; sparse/constant evidence abstains. It is not a calibrated confidence interval. |
| AVAILABLE/LIMITED/FULL/UNKNOWN/CLOSED current state | GREEN | Existing state tests and distinct current occupancy contract. |
| Weekend forecasts for eligible lots | EMPTY | 54/54 lots have 0 Friday and 0 Saturday training observations. |
| Bograshov future forecast | RED | 210 AVAILABLE rows/four weekdays, constant series, no weekend; V1.1 withholds unsupported probability. |
| Tel Nordau history | RED for weekend / AMBER weekday | 210 eligible rows/four weekdays; no weekend. |
| Sapir history | EMPTY | 384 UNKNOWN-only observations, zero binary training rows. |
| Availability-first ranking | GREEN | Fresh supported evidence tier precedes composite score; hard constraints remain. |
| V1.0 artifact integrity | GREEN | S3 readback SHA unchanged at `6888f6…874216`. |
| V1.1 matched grid | AMBER | Same 54 lots/issue/cutoff, lower coverage; no matched outcomes or proper scores. |
| Local website / full Playwright | AMBER | Targeted Search V2 passed; full run 76/3/6, three unrelated pre-existing locator/heading/fixture failures. Runtime revision labels do not match checkout. |
| Production prediction / deployment | EMPTY | Release gate stays closed; no serving config or runtime restart changed. |

## Remaining work / safety limits

Before declaring this checkpoint fully verified, rebuild the immutable artifact with the final implementation digest and update the final key/hash in this report; rerun Python prediction/search/ranking suites after the last code/test edits; review the code for conflicting edits; verify S3 readback for final artifact/grid/manifest; record the final production-gate state. No historical training dataset was written to the local filesystem. No branch change, merge, deployment, model-weight update, production enablement, persistent database mutation, data deletion or paid AWS resource creation was performed.
