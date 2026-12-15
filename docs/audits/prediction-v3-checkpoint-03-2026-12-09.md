# JUST4PARK Prediction V3 — Checkpoint 03

**Date:** 2026-12-09 (Asia/Jerusalem)  
**Checkout:** `/Users/alon/just4park`  
**Branch:** `devloper`  
**HEAD:** `d68291ea840852e8bb08ed7b5b097b6c4ca9dbb8`
**Scope:** source reconciliation, database safety, current GIS collection verification, event/context preparation, exploratory tournament and null-preserving 48-hour forecast artifact.

The owner-authored `d68291e` commit is present at `origin/devloper`. No additional commit or push was initiated during this final verification pass; the report updates and formatter-only edit listed in the working-tree status remain local.

This checkpoint leaves the production prediction gate unchanged. Experimental forecast probabilities are null because the evidence does not support a 48-hour model. Raw datasets and retrieved feature payloads remain in protected staging outside Git.

## Executive findings

- Consolidated 168,736 raw source rows into 37,812 logical identities keyed by provider lot identity, observed time and source. The canonical analysis dataset SHA-256 is `a06628d913bd8ee3ad4ee8801d7b1c7dedc19f94d3941b9fcc9db8da0555e093`.
- There are exactly **11,277 training-eligible source observations** in the only dataset whose manifest declares `real_gis`; 10,149 of the CSV's 21,426 identities are excluded as UNKNOWN (9,927) or CLOSED (222). The declaration is export provenance, not independent provider proof.
- The recovered history covers six local dates (Nov 30–Dec 3 and Dec 7–8), Monday–Thursday only. This is not 24/7 or weekend coverage.
- The active poller is configured for 600-second cycles and its Compose/database identity matches the active root project. Logs show at least six consecutive successful 94-lot writes after a 502. The running poller's source-revision label is stale (`ed403fe-dirty`) relative to this checkout; it was not restarted.
- The current parking GIS layer 970 query has 94 provider features; all 94 provider codes map exactly to retained DB `source_id` values with matching coordinates. The other 51 current DB lot records cannot be confirmed against today's layer response.
- Current official venue schedules supplied 17 session starts in the issuance-to-48-hour window. Eleven overlapping GIS 852 spans are recorded with their reported geometry/time envelopes, but broad/umbrella spans are not treated as confirmed sessions. A separate association CSV covers only the 17 official venue sessions.
- Municipal GIS 853 returned 79 point records whose reported time envelopes intersect the 48-hour window; 49 have a typed lane/road restriction field. None supplies verified route-specific delay, parking entrance blockage or lot-access effect.
- A 54-lot, 15,552-row 48-hour/10-minute experimental artifact was created with all probabilities/status predictions null. It is metadata for abstention, not an inference product.
- Focused checks: 146 passed before the final missing-`fetched_at` regression; the targeted tournament integrity suite then passed 23. After that correction the expanded prediction/GIS/database regression suite passed 236 tests.

## Database incident and protections

The prior incident report identifies the historical target as database `just4park`, PostgreSQL 16.16, container `just4park-recovered-postgres-1`, Compose project `just4park-recovered`, historical working directory `/Users/alon/Desktop/just4park-canonical-5199`, host port 5433, volume `just4park-recovered_pgdata`. The report records original revision `a4c2e1d8f907` and applied revisions `7e3a9c5d1b2f`, `a8f1d3c6e902`, and `b7c9d1e4f602`. The migration execution timestamps were not available in the inspected evidence.

Source review shows the first migration replaced booking exclusion constraints, the second added `parking_operators` and `parking_tariffs` tables/indexes, and the third added the `monthly` package enum value. These scripts describe schema changes; a before/after row comparison of the historical database was not available, so this report does **not** claim that historical parking data was unchanged. No rollback, restart, migration, or write to that historical runtime occurred in this checkpoint. Its current container/volume state is taken from the preceding audit; no new historical runtime inspection was attempted.

Before any migration, `alembic/env.py` now refuses offline mode and checks the active Compose project, database container identity, database/user/owner/superuser, server address and port, explicit environment classification, `devloper` branch, checkout Git revision and existing Alembic revision (including multiple-revision state). Destructive test fixtures run equivalent connected-identity and checkout guards, and accept only the explicitly configured isolated test DB with its dedicated non-superuser owner. `.github/workflows/ci.yml` marks the CI database class explicitly. `scripts/dev_runtime.sh migrate` identifies the development target; it does not bypass the revision/container check. The active running poller revision is stale, so migrations against that current container are fail-closed until the owner schedules an authorized rebuild/restart.

Regression tests cover wrong/historical Compose project, database, role, schema, revision, branch, server target, CI classification, and test/development crossover. Latest exact results are in the verification section.

## Historical data reconciliation

Logical identity uses `(lot_id, observed_at, source)`; status is an outcome/version value, not part of identity. Provider revision IDs were absent. No cross-dataset numeric database IDs were joined. Exact duplicate rows here mean identical source row content repeated across exports; exact repeats across sources are counted but not summed as distinct observations.

| Source | Raw rows | Logical identities | Source-only identities beyond earlier union | Key facts |
|---|---:|---:|---:|---|
| Historical gzip CSV | 90,334 | 21,426 | 1,950 over the CSV + Dec 8 union reference | 11,277 labeled; UNKNOWN 9,927; CLOSED 222; source metadata declares `real_gis` |
| Dec 8 custom dump | 37,794 | 35,862 | — | 145 lot identities; extracted with PostgreSQL 16.16 tooling into protected COPY staging |
| Dec 6 SQL A | 20,304 | 19,476 | — | Exact same logical observations as SQL B |
| Dec 6 SQL B | 20,304 | 19,476 | — | Duplicate snapshot of SQL A |
| All sources, union | 168,736 | **37,812** | — | No conflicting status identities or missing/invalid timestamps |

The prior 37,812 union was not the sum of file row counts. The two SQL exports are the same set, and their observations overlap with the CSV and Dec 8 dump. The SQL datasets and Dec 8 dump add no new logical identities beyond the earlier CSV + Dec 8 union. Among the CSV identities, `AVAILABLE` 9,348 and `LIMITED` 716 map to available; `FULL` 1,213 maps unavailable; those total 11,277 candidate labels. Its remaining 10,149 are measured UNKNOWN/CLOSED records, with no timestamp-missing, fetched-time-missing, observed-after-fetched, or conflict exclusions. Across the union, 20,564 identities have binary outcomes, but 9,287 binary identities have no verified `real_gis` source provenance and are not training eligible. The union has 17,248 UNKNOWN/CLOSED outcomes and 16,386 provenance-unverified identities. No synthetic fixtures or historical forecasts were included.

The 37,812 consolidated records include 40,608 cross-source repeated row copies; this count describes repeated content copies across the four source exports, not an additional logical-observation count. No source revision key was found. The Dec 8 archive initially failed host-side extraction because its archive version exceeded host `pg_restore`; PostgreSQL 16.16 inside the correct active container was used to extract only the occupancy COPY stream to protected staging. No database table was restored or changed.

### Analysis-ready dataset

`prediction_v3_consolidated_analysis.csv` carries canonical/source lot IDs, source, observation/fetch times, local date/hour/weekday, status, binary target, revision availability, observation age, source dataset, training eligibility and quality flags. `prediction_v3_distribution_report.json` and `prediction_v3_consolidated_manifest.json` accompany it. Original artifacts are mode 0600 in `/Users/alon/.just4park-backups/prediction-v3-checkpoint-03-staging/`; the source files remain unchanged. The consolidation utility is `scripts/consolidate_prediction_sources.py`.

The dataset contains 145 source lot keys. The historical unique identities cover Nov 30–Dec 3 and Dec 7–8 locally, Monday–Thursday. Across the union, statuses are AVAILABLE 17,168; LIMITED 1,221; FULL 2,175; UNKNOWN 16,853; CLOSED 395. The verified-source binary availability rate is 0.8924, calculated over labeled rows only. There are 37,667 same-lot observation gaps: median 10.0013 minutes, 25,265 longer than 10 minutes and 94 longer than 24 hours. Coverage is intermittent and does not imply continuous operation.

## Live collection and lot mapping

At the 2026-12-09 08:49:33 Asia/Jerusalem forecast issuance, 94 latest occupancy fetches were at most 10 minutes old. The active poller interval is 600 seconds. Read-only runtime checks identify root Compose project `just4park`, active PostgreSQL `just4park-postgres-1`, database `just4park`, and current poller `just4park-gis-poller-1`; no duplicate poller was started. Historical logs show the following consecutive successful cycles after a 502 at 05:31 UTC: 05:41, 05:51, 06:01, 06:11, 06:21 and 06:31 UTC. Each successful cycle fetched HTTP 200 and committed/upserted 94 lots with 94 snapshots. The later 06:41 cycle is visible in current row timestamps, but is not counted as one of the six log-verified cycles here. The earlier 502 recovered on a subsequent scheduled cycle; no immediate retry was observed. A sleeping local machine cannot guarantee 24/7 polling.

For all 145 stored public lots, retained `tlv_{source_id}` keys equal their DB `source_id`. Against the live official ArcGIS layer 970 response, all 94 returned `tlv_{code_achoza}` provider codes matched the active DB source IDs and lot name/coordinates exactly (maximum and median coordinate delta: 0 m). The remaining 51 retained records were not present in that response and their current provider listing/geography is unconfirmed. Coordinates in historical occupancy dumps were not used to join unrelated namespaces.

## Events and associations

The event registry and source payload checksums are in protected staging. The 48-hour issuance window was `2026-12-09T06:49:33Z` to `2026-12-11T06:49:33Z`.

- The official [Israeli Opera schedule](https://www.israel-opera.co.il/show/) listed Dec 9 at 17:00 and Dec 10 at 10:00.
- [Habima's official ticket calendar](https://tickets.habima.co.il/order/) listed Dec 9 starts at 20:00 and 20:30 and Dec 10 at 17:30 (tour), 20:00, 20:30 and 21:30.
- [Cameri's official ticket calendar](https://tickets.cameri.co.il/order/) listed five Dec 9 starts and four Dec 10 starts, from 10:00 to 20:00.
- Expo's official listing advertised a Nov 30–Dec 16 Festigal envelope. No daily Dec 9/10 session times were verified, so the envelope is not treated as continuous activity.
- Charles Bronfman Auditorium, Menora and Bloomfield did not yield verified exact sessions in the horizon. No authoritative marathon/night-run session was verified.
- Municipal [GIS layer 410](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/410/query) returned zero current features in the inspected query; this does not establish no events exist elsewhere. GIS [layer 852](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/852/query) returned 194 route records, 11 reported time spans overlap the forecast window. [Layer 853](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/853/query) returned 79 point records with overlapping reported time envelopes.

The registry holds 17 individual official venue session starts and 11 relevant GIS spans, all with source/retrieval evidence and explicit unknown end/attendance/capacity fields. GIS records with multi-day or umbrella timing are provenance-only and are not marked activation eligible. Free-text crowd text is not converted into typed attendance. The venue calendars do not publish verified end time, attendance or capacity.

`event_to_parking_associations.csv` contains 136 lot associations for those 17 identifiable venue sessions, inclusive of the provisional 1 km radius for unknown attendance. Each session has eight affected lots; four Cameri/Opera-associated lots or five Habima-associated lots have historical binary observations and recent valid occupancy within two hours. Research eligibility is false for all rows because matched historical event periods are unavailable. Distances are geodesic venue-to-lot distance, sorted by distance per session. Exact per-lot status/freshness, historical availability, and limitations are machine-readable in that private file. Current status, last valid occupancy and unknown stale states are separate fields. Expo has no session-level lot activation calculation. The radius is a conservative feature policy, not a forecast penalty or full-lot claim.

The event feature aggregator in `services/prediction_service/context.py` supports point-in-time coverage, per-event activation, known/unknown attendance, overlap counts, distance, phase and affected capacity. It was not used to adjust probabilities. Tests cover exact policy boundaries, inclusive spatial radius, unknown coverage/end and multi-event overlap.

## Traffic and road disruption

The existing `services/public_lots_service/services/navigation_provider.py` calls Amazon Location `CalculateRoutes` with traffic-aware routing for a requested route ETA. It is an individual route integration, not a city traffic feed. No paid call was made. No current traffic delay series, route-specific closure effect, diverted demand, entrance-blocked state or closed-parking capacity signal was verified. In the 79 GIS 853 rows, 49 have a typed lane/road restriction; `parking_entrance_blocked` and `traffic_delay_minutes` remain unknown. These records are staged with three nearest lots by straight-line distance only; proximity does not mean access is blocked. Missing traffic information is kept unknown, not zero. Traffic, closures and nearby unavailable-capacity features are not integrated into the prediction model.

## Statistical research and model tournament

The source dataset has only six local dates and no weekends. A real-data tournament was rerun on the provenance-declared CSV with chronological train/validation/calibration/holdout partitions and a 10-minute issue stride. The holdout contains only two local weekdays, and per-lot hourly coverage is sparse. Therefore scores below are diagnostic exploratory results, not release evidence.

| Horizon | AS-OF examples | Chronological train | Holdout | Coverage | Markov Brier | Best tested holdout Brier | Best tested log loss |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 min | 4,867 | 1,930 | 725 | 24.53% | 0.02715 | Random forest 0.02403 | Random forest 0.08321 |
| 30 min | 4,348 | 1,493 | 702 | 21.91% | 0.03248 | Markov 0.03248 | Markov 0.12373 |
| 60 min | 3,406 | 1,092 | 540 | 17.16% | 0.03661 | Markov 0.03661 | Markov 0.13673 |
| 120 min | — | — | — | — | — | — | Insufficient history for four partitions |

At 10 minutes, the random forest's holdout calibration error was 0.01432 and false-availability rate 1.39%; persistence was Brier 0.02619 and false-availability 1.39%. At 30 minutes Markov false-availability was 3.58%; at 60 minutes it was 2.99%. These metrics are based on a single small chronological holdout and highly overlapping lot/time observations. Existing candidates include persistence, seasonal mean, Markov, logistic regression, random forest and histogram gradient boosting. The tournament does not yet implement the requested global empirical or recency-weighted baselines. No independent event-period matched comparison was possible, and no causal effect or event penalty is estimated.

The requested persistence profile was measured on leakage-safe issue/target pairs (10-minute issue stride). It uses the current binary state as a deterministic persistence forecast; rows overlap in time and are not independent.

| Horizon | Matched pairs | Lots | Target availability rate | Persistence accuracy | Persistence Brier | False availability among predicted available |
|---:|---:|---:|---:|---:|---:|---:|
| 10 min | 4,867 | 54 | 89.17% | 96.18% | 0.0382 | 2.01% |
| 20 min | 4,643 | 54 | 89.38% | 95.33% | 0.0467 | 2.35% |
| 30 min | 4,348 | 54 | 89.70% | 94.48% | 0.0552 | 2.71% |
| 60 min | 3,406 | 54 | 90.40% | 93.10% | 0.0690 | 3.38% |
| 120 min | 2,794 | 54 | 90.41% | 91.91% | 0.0809 | 4.07% |
| 180 min | 2,362 | 54 | 90.52% | 91.07% | 0.0893 | 4.91% |
| 360 min | 1,241 | 54 | 91.38% | 89.69% | 0.1031 | 4.85% |
| 720 min | 1,102 | 54 | 88.93% | 83.30% | 0.1670 | 8.54% |
| 1,440 min | 1,385 | 54 | 87.08% | 86.79% | 0.1321 | 6.76% |
| 2,880 min | 1,013 | 54 | 94.37% | 94.08% | 0.0592 | 1.93% |

The apparently stronger 2,880-minute result is a sparse-data composition effect, not evidence that persistence recovers at 48 hours. It comes from only four weekday dates and availability is highly imbalanced. No confidence intervals are reported because repeated overlapping lot/time rows are not independent. Reproduction: `scripts/analyze_prediction_transitions.py` writes `transition_research.csv` into protected staging. Weather remains excluded.

During this work an additional AS-OF integrity defect was fixed: when `fetched_at` is absent, normalization previously substituted `observed_at`, creating invented availability-time provenance. Missing fetch time now becomes null and is dropped by normalization. A regression first failed against the old behavior, then passed with the fix.

## Experimental 48-hour artifact

The protected `experimental_forecast_48h.csv` contains 54 lots with at least one eligible labeled history row and exactly 288 future 10-minute target slots per lot (15,552 rows) from the current issuance. `availability_probability`, `baseline_probability`, and `predicted_status` are null for every row. The artifact is explicitly `experimental_only; probability unavailable`; it is not stored in occupancy tables and cannot be served. Events and closure counts are unknown in forecasts; the feature coverage field distinguishes partial/unknown coverage and excludes weather. No historical or future probability curve can be shown without inventing values. A historical curve/report by selected lot and event/closure overlay is not yet generated.

## Verification

The missing-fetch regression first failed against the unsafe fallback, then `tests/prediction_service/test_tournament_input_integrity.py` reported **23 passed** after the fix. The final expanded command, against the protected `just4park_test` database, was:

```text
.venv/bin/pytest -q --tb=short tests/prediction_service tests/public_lots_service/test_forecast_training.py tests/public_lots_service/test_context_forecast.py tests/public_lots_service/test_occupancy_provider.py tests/public_lots_service/test_gis_client.py tests/public_lots_service/test_gis_freshness.py tests/test_gis_poller.py tests/test_export_occupancy.py tests/test_database_target_guard.py tests/test_database_safety.py
```

Result: **236 passed**, 0 failures, 0 setup errors, 0 skips, in 50.53 seconds. `ruff check .`, targeted `ruff format --check`, and `git diff --check` passed after the correction. This includes the same 208 prediction/GIS/export tests cited by Checkpoint 02 plus the database guard/safety and consolidation tests. No full repository-wide suite was run.

The final 236-test run includes the Checkpoint 02 set and the added database guard/safety and consolidation regression tests. No complete repository-wide suite was run.

## Files changed

- `.github/workflows/ci.yml`
- `alembic/env.py`
- `scripts/dev_runtime.sh`
- `scripts/analyze_prediction_transitions.py`
- `scripts/consolidate_prediction_sources.py` (new)
- `scripts/database_target_guard.py` (new)
- `services/prediction_service/context.py`
- `services/prediction_service/tournament.py`
- `tests/conftest.py`
- `tests/database_safety.py`
- `tests/integration/conftest.py`
- `tests/prediction_service/test_consolidation.py` (new)
- `tests/prediction_service/test_event_activation.py`
- `tests/prediction_service/test_tournament_input_integrity.py`
- `tests/test_database_safety.py`
- `tests/test_database_target_guard.py` (new)
- This audit report.

## PRED status

| Task | Status | Evidence / remaining work |
|---|---|---|
| PRED-001 | Complete for audit | Existing implementation and historical incident recorded; historical DB untouched. |
| PRED-002 | Complete for recoverable file union; lineage partial | 37,812 logical identities; 11,277 CSV training-eligible; 9,287 binary rows without verified provenance excluded. |
| PRED-003 | Partial | Analysis-ready CSV/manifest/distribution report created; no integrated point-in-time context table. |
| PRED-004 | Partial | GIS 970 mapping validated for 94 current provider features; 51 retained lot mappings unconfirmed. |
| PRED-005 | Partial | Current official venue schedules and GIS sources verified; named venues, recurrence, licensing/freshness and municipal sources incomplete. |
| PRED-006 | Partial | Event feature aggregation implemented/tested; not connected to historical model inputs. |
| PRED-007 | Partial | 136 venue-session associations generated; event-history matched-control research unavailable. |
| PRED-008 | Partial | 79 municipal point disruption rows staged; no route access, delay, diversion or entrance effect integration. |
| PRED-009 | Partial | Current-as-of event/closure metadata staged separately; full historical point-in-time feature join not built. |
| PRED-010 | Partial | Descriptive persistence profile measured at all ten horizons; transitions by lot/hour/day, uncertainty intervals and matched baselines remain outstanding. |
| PRED-011 | Partial | Short horizon models measured; global and recency-weighted baselines plus full per-lot diagnostics missing. |
| PRED-012 | Complete as null abstention artifact | 15,552 10-minute rows over 54 lots; every probability null; no production serving. |
| PRED-013 | Partial | 236 combined prediction/GIS/database tests passed on the corrected working tree; full repository-wide suite not run. |
| PRED-014 | Partial | This audit and artifacts documented; selected-lot curves/report and full progress-tracker update pending. |
| PRED-015 | Pending | No matched event/non-event historical evidence. |
| PRED-016 | Partial | Existing route ETA is traffic aware; city traffic/closure features not integrated. |
| PRED-017 | Complete for gate status | Production serving remains disabled/unchanged; no new model is registered or activated. |

## Remaining blockers and approval boundary

1. The source history is four weekdays of collection dates (six local dates), not sufficient for a reliable model, weekend effect or 48-hour horizon.
2. Current runtime poller image revision is stale versus `devloper`. Rebuild/restart and any migration require the owner's planned maintenance approval.
3. 51 retained GIS lots lack current provider-layer confirmation; exports lack stable provider revision IDs.
4. Several venue schedules, event end times and expected attendance are unavailable. Municipal road work data does not establish access effects.
5. Global/recency baselines, all requested transition horizons, event matched controls, full integrated point-in-time feature dataset and selected-lot forecast visualization remain outstanding.

No formula, event coefficient, production probability adjustment, migration, runtime restart, poller restart, historical DB write, merge, or deployment occurred. The owner-authored `d68291e` commit is the current pushed head; I did not create an additional commit or push. No further owner decision is needed to preserve the experimental artifacts. Owner review is required before changing forecast weights, activating serving, or scheduling runtime rebuild/migration work.
