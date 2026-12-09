# Prediction V1 Checkpoint 11: Explainability, Night Edge Cases and Runtime Provenance

**Audit date:** 2026-12-09 (Asia/Jerusalem)  
**Checkout:** `/Users/alon/just4park`, branch `devloper`, HEAD `e89d224` at report preparation  
**Scope:** Read-only inspection of the live local runtime and database; isolated synthetic model tests; no model, active database, service configuration, or production-gate changes.

## Executive findings

- The live local site and Public Lots API responded successfully. Authenticated Search V2 returned real-lot predictions from V1.0.0. The responses are marked `experimental`, `reliability=low`, and `validated_for_production=false`; the production release gate is false.
- The verified V1 artifact is 1,745,298 bytes with SHA-256 `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`. The running service uses a checksum-verified file in its Docker model-cache volume. S3 was used to populate the cache on the earlier startup/cache miss; current inference reads the local cache and does not fetch the artifact for each search.
- The artifact contains 11,277 observations for 54 lots, from only four local dates (Monday through Thursday, 2026-11-30–2026-12-03). Weekend inference correctly abstains. Workday lots commonly use fallback level 4 and 205–210 rows across four dates. Those rows are not 205–210 independent days or independent trials.
- The generic “current occupancy contribution withheld; history weight renormalized” message in the captured 20:00 forecast was caused by `fetched_at` being 1,004 seconds before issuance, exceeding V1’s 600-second limit. A transition estimate existed for nine of the ten lots, but V1 withheld all current-state contribution because the fetch was stale. At the 50-minute rounded horizon, the configured weights were 80% history / 20% transition; applied weights became 100% / 0%.
- A second issue was reproduced: `current_is_stale` is passed to the serving request but is not forwarded to V1. With an old `observed_at` and a 2-minute-old `fetched_at`, V1 returned the same result and applied a 30% current-state weight whether the stale flag was false or true. The GIS field’s timestamp semantics are not established by the provider metadata, so the product rule for that case still needs provider clarification.
- Exactly one active GIS poller was present. Two consecutive 600-second cycles at 17:30 and 17:40 UTC each archived 94 rows. Eight archived cycles reconcile to 752 local snapshot rows; pending and failed outbox operations are both zero. Two separate cycle IDs 17 seconds apart at 17:10 UTC are an activation-period anomaly worth reviewing; they do not change the current single-poller count.
- The V1/frontend policy is intact: the site labels the result as experimental research, does not present the probability as a free-space count, and Search V2 does not use an unvalidated probability for production ranking. Prediction release remains disabled for production.

## 1. Runtime provenance

| Component | Observed runtime | Image digest | Source revision label | State |
|---|---|---|---|---|
| Frontend | `just4park-frontend-1` | `sha256:ee325c531e4c309ca2e341523eefd28514de7b73ec22c11eaba7477c16735ac2` | `ed403fe-dirty` | Running; `/` returned HTTP 200 |
| Public Lots API | `just4park-public-lots-service-1` | `sha256:362c9a6433bfd069cb24dacb73c7d57cabdfe8cb4f743778faeead190230b9fa` | `1f34d5e-dirty` | Running; `/health` returned HTTP 200; restart count 5 |
| GIS poller | `just4park-gis-poller-1` | `sha256:118530236963c206b662e29e7cc38a738b4d132a606fe71a9a2aee0891a525c9` | `1f34d5e-dirty` | Running; restart count 0 |

The active checkout was on `devloper` at `e89d224`; the running image labels differ from that checkout. No service was restarted or replaced during this audit. There was exactly one running container labeled as the active `gis-poller` service. Historical poller containers found by label were exited.

Safe runtime diagnostics reported:

- `ENV=dev`, `PREDICTION_MODE=experimental_preview`, V1 preview enabled, model version `1.0.0`.
- `PREDICTION_RELEASE_GATE_PASSED=false`.
- `s3_credentials.available=true`, provider `assume-role`; last observed lease expiry `2026-12-09T18:11:03Z`. Secrets and credential values were not read or printed.
- Model `storage_source=local-cache`, checksum verified, SHA-256 matches the pinned digest above. The cache file is in a named Docker volume, not a host bind mount.
- An earlier startup diagnostic recorded `storage_source=s3` and a successful S3 read before caching. The active process now loads the verified local file. S3 is not contacted per Search V2 inference.
- Search V2 was called with an authenticated existing local user and `routing_enabled=false`, so the test did not call the external route provider. It returned HTTP 200 with six candidates and three recommendations. The response model version was `1.0.0`; all three returned recommendations had `serving_mode=experimental`, `reliability=low`, and `validated_for_production=false`.
- The frontend has HTTP 200 and 303 frontend tests passed. Its component test verifies experimental forecasts show the Hebrew research-only warning and no numeric percent. Search V2 ranking gates forecast probabilities on production validation; an experimental score is not promoted to a production recommendation.

## 2. Ten-lot forecast calculation

The calculation uses the real V1 artifact and the latest snapshot captured for each selected lot at 16:50:06.013215 UTC. Issue time was frozen at `2026-12-09T17:06:50.055224Z`; target was `2026-12-09T18:00:00Z` (20:00 Israel time). Exact ETA was 53.165746 minutes and V1 rounded it to 50 minutes. The last source poll represented in these inputs was 16:50:06 UTC.

At 50 minutes, V1 configures current-state weight 0.20 and history weight 0.80. Each final value below was recomputed from the actual components. Since the fetch was 1,004.042 seconds old, applied weights were history 1.00 and current 0.00. The conditional transition values are shown for explainability; they were not used in these outputs.

| Lot | Current status | Status timestamp (UTC) | Historical n / dates | Available / full | Historical p | Conditional p | Applied H/C | Final experimental p |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `tlv_10` Bazel | UNKNOWN | 16:42:27 | 205 / 4 | 175 / 30 | 0.850242 | unavailable | 1.00 / 0.00 | 0.850242 |
| `tlv_11` Tel Nordau | AVAILABLE | 16:42:27 | 210 / 4 | 180 / 30 | 0.853774 | 0.915254 | 1.00 / 0.00 | 0.853774 |
| `tlv_12` HaArad | AVAILABLE | 16:42:27 | 210 / 4 | 200 / 10 | 0.948113 | 0.975610 | 1.00 / 0.00 | 0.948113 |
| `tlv_13` Golda | AVAILABLE | 16:42:27 | 210 / 4 | 210 / 0 | 0.995283 | 0.993464 | 1.00 / 0.00 | 0.995283 |
| `tlv_14` Bruria | AVAILABLE | 16:42:27 | 210 / 4 | 210 / 0 | 0.995283 | 0.993464 | 1.00 / 0.00 | 0.995283 |
| `tlv_15` Bnei Dan | AVAILABLE | 16:42:27 | 210 / 4 | 183 / 27 | 0.867925 | 0.972973 | 1.00 / 0.00 | 0.867925 |
| `tlv_16` Hevra Hadasha | AVAILABLE | 16:42:27 | 210 / 4 | 206 / 4 | 0.976415 | 0.977778 | 1.00 / 0.00 | 0.976415 |
| `tlv_17` Bugrashov | AVAILABLE | 16:42:27 | 210 / 4 | 210 / 0 | 0.995283 | 0.993464 | 1.00 / 0.00 | 0.995283 |
| `tlv_18` Mirsham | AVAILABLE | 16:42:27 | 210 / 4 | 201 / 9 | 0.952830 | 0.971223 | 1.00 / 0.00 | 0.952830 |
| `tlv_167` Hof Tel Baruch | AVAILABLE | 16:42:27 | 210 / 4 | 210 / 0 | 0.995283 | 0.993464 | 1.00 / 0.00 | 0.995283 |

For `tlv_11`, for example, the 50-minute conditional transition estimate was 0.915254, but stale fetch age suppressed its configured 0.20 weight; the final is therefore exactly the historical 0.853774. The complete CSV includes each lot’s fetched timestamp, age, configured and applied weights, fallback, reasons, and a formula check.

The live Search V2 request at 17:41:36.954 UTC also matched an independent reconstruction from current model inputs. Example for `tlv_86`: history `0.9460784314`, current AVAILABLE transition `0.9857142857`, weights `0.70/0.30`, final `0.9579691877`. The response’s exact probability was `0.95796918767507`. `tlv_16` and `tlv_13` similarly matched their component calculations. Their current occupancy rows were fetched at 17:40:25 UTC and had observed ages about 9.16 minutes at issue time.

## 3. Nighttime tests and edge cases

The actual artifact was evaluated at Friday 2026-12-11 02:00 and Saturday 2026-12-12 02:00 Asia/Jerusalem. Issue time was exactly 24 hours before each target. Both forecasts returned `null` with `insufficient weekend history; Friday/Saturday is not inferred from workdays`. No Monday–Thursday behavior was borrowed.

Synthetic controls were generated only in temporary files under `/tmp`, passed through the production V1 CSV loader, artifact constructor, artifact validator, and actual model inference. No synthetic rows were inserted into any PostgreSQL database.

| Case | V1 result | Check |
|---|---|---|
| B: stable empty lot, three Fridays, 10-minute observations, target Friday 02:00 | 21 rows in the eligible ±30-minute cohort across 3 dates; Beta(1,1) probability `(21+1)/(21+2)=0.956522`; actual V1 matched | Passed; fallback level 3 |
| C: stable full lot | Probability `(0+1)/(21+2)=0.043478`; actual V1 matched | Passed; no hardcoded probability |
| D: unchanged AVAILABLE with a successful confirmation fetched 5 minutes before issue | V1 included a real transition estimate and used 30% current weight at 30 minutes | Passed under fetch-age rule; provider caching semantics remain unknown |
| E: unchanged AVAILABLE with no valid confirmation for 660 seconds | Current transition became null, history was renormalized to 100%, and V1 added the stale limitation | Passed; 660 seconds exceeds the configured 600-second maximum |
| F: repeated copy of the same `(lot, observed_at, source)` | Direct V1 input grew from n=21 to n=22 and probability from 0.956522 to 0.958333 | Model-builder gap reproduced; the historical consolidation stage deduplicates this identity, and the current artifact has zero repeated logical observation identities |
| G: valid immediate FULL vs unsupported weekend forecast | Fresh immediate FULL returned `0.0`; missing weekend history returned `null` | Passed; zero remains distinct from unavailable |

Additional real-model checks covered both current AVAILABLE and FULL at 10, 30, 60, 120, and 180 minutes. At 30 minutes, AVAILABLE produced conditional 0.936000 and final 0.878442; FULL produced conditional 0.206897 and final 0.659710. Stale fetches withheld the current component. At 180 minutes the configured current weight is zero, so the transition component is not used.

## 4. Freshness, timestamp meaning and evidence independence

- The GIS layer metadata exposes `tr_status_chenyon` as a date field with alias “תאריך סטטוס חניון” (“parking status date”). The source’s `date_import` is mapped as the provider import/load timestamp. The metadata does not define whether `tr_status_chenyon` is a measurement instant, a last-status-change instant, or another update timestamp; it is not safe to assert those semantics from the alias alone. See [Tel Aviv GIS layer metadata](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/layers).
- The collector stores `observed_at` and local `fetched_at`, but does not persist the provider `date_import` value. That prevents the current audit trail from distinguishing an unchanged status freshly confirmed by the provider from an old cached provider response. A successful HTTP fetch proves retrieval time, not provider-side freshness.
- V1 freshness uses `source in {live, cv}` and `0 <= issue-fetched_at <= 600s`. It does not check `current_observed_at` or `current_is_stale`. Serving accepts `current_is_stale` but omits it when it invokes the V1 model. An isolated serving probe with identical inputs and `current_is_stale` set to false and true returned identical probability `0.8784415094` and weights `0.70/0.30`. This is a confirmed flag-propagation gap; whether it must suppress the current estimate depends on provider timestamp semantics.
- Ingestion interprets the GIS epoch-encoded local wall clock in `Asia/Jerusalem` and rejects an observed timestamp later than fetch time. The resulting row becomes UNKNOWN when unusable. The active database currently has 9,873 snapshots for 145 lots and zero rows with `observed_at > fetched_at`.
- The artifact itself has 11,277 unique logical observations and four dates. However, V1 reports `effective_sample_size = n`, so ten-minute polling can produce 205–210 rows per lot from only four dates and strongly correlated occupancy states. The artifact builder does not independently deduplicate; deduplication currently relies on the consolidation script. The model’s static limitation text also says “six local dates” although this artifact contains four. These inflate apparent evidence or misstate provenance and should be corrected before increasing user exposure.
- There was one GIS poll failure at 17:01 UTC while the API service was unavailable; successful 600-second polls resumed at 17:10 and continued through 17:40. At the time of the audit, the poller logs showed successful ingestion at 17:10, 17:20, 17:30, and 17:40.

## 5. Archive and cloud status

Protected runtime diagnostics at 17:40 UTC returned credentials available through `assume-role`, S3 write passed, archive interval 600 seconds, and model checksum verified from local cache. The same endpoint reports S3 read as `unverified` because its code only labels reads “passed” when the current artifact source is literally `s3`; this does not describe the earlier successful S3 cache fill. This readiness field should distinguish “downloaded from S3 at startup” from “loaded from verified local cache.”

| Cycle | Fetch time UTC | Rows | Raw object (version) | Parquet object (version) | Payload SHA-256 |
|---|---|---:|---|---|---|
| `24987e9a-7ad9-49db-8aa9-2dd65086e6b1` | 17:30:25.150655 | 94 | `raw/gis/year=2026/month=12/day=09/collection_cycle_id=24987e9a-7ad9-49db-8aa9-2dd65086e6b1.json.gz` (`UYHeUWethIOSya3jPv6UcmUHj2vI.Jm7`) | `analytics/gis/year=2026/month=12/day=09/collection_cycle_id=24987e9a-7ad9-49db-8aa9-2dd65086e6b1.parquet` (`AbfykcZT15bw.3YJMhhz1LkKks5rob.z`) | `a5b7989a0da41176e18cefd98f1369767bd5f959f5716e68916f3da1458b1c01` |
| `5cc9fbee-efb4-4c6c-b1ba-0affa53273d3` | 17:40:25.342746 | 94 | `raw/gis/year=2026/month=12/day=09/collection_cycle_id=5cc9fbee-efb4-4c6c-b1ba-0affa53273d3.json.gz` (`.FqkSHKRdplcFhSm5FQL2P_M5r8qHJo7`) | `analytics/gis/year=2026/month=12/day=09/collection_cycle_id=5cc9fbee-efb4-4c6c-b1ba-0affa53273d3.parquet` (`hsdQ8ilT5WTwaAYV1r_oLwS.LxqRjdJd`) | `232a74b059381bf2ede685d43b5fff6135e6abc038b27ab722325d59f38498ea` |

At 17:40:42 UTC the outbox had 8 archived cycles, 752 archived observations/snapshot rows, 0 pending operations, 0 failed operations, and exact reconciliation (`752 == 752`). The archive worker writes compressed raw JSON and Parquet batches. These ongoing S3 archive objects are not read by model training or request inference. The V1 artifact contains its own embedded historical observations; the runtime loads it once and makes local in-process predictions. No AWS compute performs model inference.

## 6. Tests and verification

- Backend V1/prediction/S3 cache/registry/consolidation and Search V2 suites, including database-backed authenticated endpoint cases: **238 passed**, run against a temporary non-superuser `just4park_test_runner` PostgreSQL database with no published port. The approved isolated test target was configured with `CI=true`; the active `just4park` database and shared `just4park_test` database were not used or modified. A cleanup command for `just4park-checkpoint11-test-runner` and `just4park-checkpoint11-test-pg` stalled when Docker management stopped responding; Docker CLI status checks also hung, so removal could not be confirmed. They have no published ports or persistent volumes. Once Docker responds, verify and remove only these temporary containers with `docker rm -f just4park-checkpoint11-test-runner just4park-checkpoint11-test-pg`.
- Adjacent V1 artifact training/report/rolling-grid, Search V2 contract, forecast-confidence and context-forecast tests: **37 passed** (`tests/scripts`, `tests/shared`, and non-database public-lots tests).
- Frontend: `npm test -- --run` — **303 passed across 36 test files**. The expected ErrorBoundary test logs a deliberate render exception to jsdom while passing.
- Authenticated live local Search V2: HTTP 200; model version, experimental mode, low reliability, and `validated_for_production=false` were confirmed in the real response. Routing was disabled in the request.
- Local site `/`: HTTP 200. Public Lots `/health`: HTTP 200.
- Formula checks for all ten forecast rows passed. Synthetic Friday stable-empty/full predictions matched the Beta-smoothed cohort calculations. Friday/Saturday missing-history cases abstained.

## 7. Prioritized follow-up

1. Confirm the GIS provider’s timestamp semantics and persist `date_import` plus validation/quality flags. Then define whether a fresh poll with an old provider timestamp may contribute to V1.
2. Pass the candidate’s `current_is_stale` state into V1 or explicitly replace it with a verified provider freshness contract; add a regression test for stale `observed_at` with fresh `fetched_at`.
3. Deduplicate logical observations at artifact construction as well as consolidation, and calculate effective evidence at a lot/day or another autocorrelation-aware unit. Keep V1 weights unchanged until that evaluation is approved.
4. Derive the model limitation text from artifact metadata; fix the current hard-coded six-date statement, since the artifact has four dates.
5. Update S3 readiness to report cache provenance and last actual S3 read separately. Exercise a credential refresh after the current assume-role lease expires; this audit confirmed current assume-role credentials and successful uploads but did not force a post-expiry rotation.
6. Review the two 17:10 UTC cycle IDs that are 17 seconds apart to establish whether a short activation overlap or a manual ingest produced the extra cycle. Current runtime has one active GIS poller and the following 17:30/17:40 cycles are spaced by 600 seconds.
7. Keep production predictions gated off until weekend evidence, provider freshness semantics, effective sample size, and external validation are resolved.

## Artifacts

- [Ten-lot explainability CSV](prediction-v1-checkpoint-11-real-lots.csv)
- [Ten-lot explainability JSON](prediction-v1-checkpoint-11-real-lots.json)
- [Controlled nighttime cases and weekend results JSON](prediction-v1-checkpoint-11-night-fixtures.json)
- [Controlled nighttime cases CSV](prediction-v1-checkpoint-11-night-fixtures.csv)
- [Real-model transition/horizon matrix JSON](prediction-v1-checkpoint-11-calculation-checks.json)
- [Ten-lot component chart](prediction-v1-checkpoint-11-real-lots.svg)
- [Current GIS status, timestamps, history, conditional and final probabilities](prediction-v1-checkpoint-11-observations-and-predictions.svg)
- [Nighttime fixture chart](prediction-v1-checkpoint-11-night-fixtures.svg)
