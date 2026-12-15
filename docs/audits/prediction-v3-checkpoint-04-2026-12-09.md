# JUST4PARK Prediction V3 — Checkpoint 04

**Status:** Research outputs produced; production activation remains disabled.  
**Workspace:** `/Users/alon/just4park`, branch `devloper`.  
**Checkpoint date:** 2026-12-09 (Asia/Jerusalem).  
**Historical record:** Checkpoint 03 remains unchanged. This report restores the original PRED-001–017 mapping; it does not reinterpret old numeric rows in the shared task register.

## 1. Git and active runtime identity

- The active branch remains `devloper`, HEAD `41219db3f1e900c049bcf505b075c3fb2f106b80`, aligned with `origin/devloper` at final verification. The owner advanced and committed the shared checkout while this work was underway; prediction changes were captured in owner commits `83c7a5f` and `93f81b9`. This agent did not issue a commit or push. The only remaining worktree changes at final verification were this Checkpoint 04 report and the task-register addendum; unrelated owner edits were preserved.
- Runtime evidence was captured read-only earlier in this checkpoint. The active Compose project was `just4park`, and the only observed GIS collector was `just4park-gis-poller-1`, container ID `521ade47ff33054c50f867c34a972b921c7be141a1a72d524c31b669ea2ff0e9`, image `just4park-gis-poller`, source label `ed403fe-dirty`, restart count `0`, started `2026-12-08T22:19:17Z`. It had no published host port. No duplicate host poller was found.
- Compose supplied `GIS_POLL_INTERVAL_SECONDS=600`; the collector code defaults to 120 and rejects only values below 30. The active deployment configuration therefore provides 600 seconds, but the application itself does not enforce an exact 600-second interval. Do not change it during an image update.
- In the captured approximately nine-hour log window: 47 completed HTTP 200 cycles, 8 HTTP 502 failures, and 1 connection failure. Most recent observed success was `2026-12-09T07:31:59.359Z`, with 94 upserts, 94 snapshots, and 486 forecast bins. Six preceding successful cycles also reported 94 lots. Latest DB sample had `max(fetched_at)=2026-12-09T07:31:52.072907Z`, 4,421 `source=live` rows across 145 lot IDs, and 94 live rows fetched within ten minutes. These are a bounded log/database snapshot, not a 24-hour health claim.
- The active PostgreSQL target was database `just4park`, user `postgres`, PG 16.16, `pg_is_in_recovery=false`, Compose project `just4park`, persistent volume `just4park_pgdata`, host port `127.0.0.1:5433`. No migration or runtime restart was performed.
- `occupancy_snapshots` does not have a collection-window deduplication key. In the captured poller window, 4,421 rows mapped to 3,869 unique `(lot_id, observed_at, source)` identities, leaving 552 repeated identities. A two-hour sample had 1,128 rows and 1,128 such identities. The collector writes snapshots on unchanged status polls.
- Protected pre-upgrade evidence: `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/occupancy_snapshots_before_poller_upgrade.dump`, SHA-256 `2eff95b0e4cac7eaf7928dd521bf817c0ab70db4cea420c524b70b0b0c32faf1`; its custom archive TOC was verified inside the active PostgreSQL container. No table was restored or modified.
- The current image is stale relative to the checkout. A safe same-service upgrade/runbook is: capture current image digest, container labels, 24-hour logs and DB freshness; retain a table-specific verified dump; build only the approved `devloper` source revision; verify 600-second effective interval; replace only the existing `gis-poller` service in the `just4park` project during owner-approved maintenance; verify image/revision and at least three successful cycles; rollback to the retained digest if writes or freshness fail. Preserve PostgreSQL, volumes, logs and the previous image. No upgrade was executed.
- Weekend/24×7 readiness remains **RED**: this local machine is not a reliable always-on host, weekend collection has not been observed, failures have no durable counter/alert, and no cloud host was authorized or provisioned.

## 2. Historical inventory and provenance

The regenerated protected consolidated dataset is under `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/consolidated-v2/`:

| Measure | Result |
|---|---:|
| Raw source rows | 168,736 |
| Logical `(lot, observed_at, source)` identities | 37,812 |
| Exact repeated source copies | 40,608 |
| Binary labeled observations | 20,564 |
| Training-eligible, manifest-declared binary observations | 11,277 |
| Additional unverified binary observations | 9,287 |
| Supported source lot IDs | 145 |
| Independently verified provenance | 0 |
| Synthetic observations identified | 0 |

The evidence is not sufficient to call any historical row independently verified: the archived snapshots have no original provider payload, provider observation/revision ID, or immutable source response. The CSV export says `source_type=real_gis`, so its rows are **manifest-declared**, not independently proved. The 9,287 additional binary observations all come from the Dec 8 custom DB archive and have `source=live` but no qualifying lineage field; matching a lot ID or plausible status does not prove provenance.

| Provenance class | Consolidated records | Binary outcomes | Training status |
|---|---:|---:|---|
| Independently verified | 0 | 0 | none |
| Manifest-declared | 21,426 | 11,277 | eligible as research candidates only |
| Unverified | 16,386 | 9,287 | excluded from model fitting |
| Synthetic | 0 | 0 | none found in recovered inputs |
| Unknown | 0 | 0 | no source-dataset-less records in these four exports |

The 9,287 unverified labels are `AVAILABLE=7,820`, `LIMITED=505`, `FULL=962`. Source `source_type` and the raw payload lineage differ: `scripts/export_occupancy.py` does not establish a DB `source_type`, while the historical CSV manifest declares it. The consolidator now records `provenance_class` and a policy note in the manifest rather than promoting DB rows based on their status or lot identity.

The 51 retained lot IDs absent from the current 94-feature layer 970 response remain **historical provider records; current presence unresolved**. Upsert ingestion does not tombstone absent IDs, and no complete archived layer history or provider removal record was found. They cannot safely be classified as removed, temporarily absent, static, or another provider record. None were deleted.

Manifest version `prediction-v3-consolidated-2`; dataset SHA-256 `bb56853abffb3603dc38b699887982eb58235e54d6d9bdbc45085d1e8ba3373c`. Manifest SHA-256 `0d3810449621b95880c4eb3925de592da9cac9bb9be18bcd1707c414414269d7`. All staged outputs are outside Git and mode `0600` in a mode `0700` directory.

## 3. AS-OF correction and feature boundaries

Layer 970 exposes a current `UniqueId` refresh marker and a separate `tr_status_chenyon` timestamp. In the retrieved 94-feature response, `UniqueId` was the same recent layer refresh time while `tr_status_chenyon` had only eight distinct values. The app had stored the latter as `observed_at`; it represents status-change duration and can be old while the poll is fresh.

The tournament now treats `fetched_at` as the collector's sample time and freshness age, retains provider `observed_at` as status duration, and labels target states from later fetched samples. The feature schema is v3 and records this freshness basis. This interpretation is supported by the poller repeatedly fetching the current GIS status; it is still manifest-declared historical lineage. A regression proves that a refetch of an unchanged status yields 60-second poll age while preserving 680 seconds of provider status duration. A separate test proves that subsequent poll samples can label an outcome even if the provider status-change timestamp stays unchanged.

Closures now remain `null` without verified closure coverage. Only an explicit `closure_active=True/False` produces `1.0/0.0`. Context data is not yet joined into historical model examples or production ranking; event and road-access fields therefore remain unavailable rather than being filled with zero.

## 4. Event schedule, spatial associations and road access

The time-stamped event source audit is [prediction-v3-checkpoint-04-event-sources-2026-12-09.md](prediction-v3-checkpoint-04-event-sources-2026-12-09.md). It records the rolling 48-hour research snapshot, source URLs, retrieval/known-at caveat, published runtimes, and missing attendance/capacity/session evidence. The verified official venue calendar slice contains 17 individual starts, primarily Habima, Cameri and Israeli Opera. Published runtimes support estimated ends only for specific shows; the file does not treat venue capacity as attendance. Expo/Festigal dates are event envelopes without per-session timetable. Menora capacity sources conflict; Hapoel–ASVEL venue is unconfirmed; no in-window Bloomfield match or night run was established by the bounded source search.

The protected association output from the prior event retrieval contains 136 event-to-lot rows, 17 unique title/start/venue sessions, 9 unique associated parking lots and 64 unique title/lot pairs. It is a discovery/association artifact, not an impact estimate. During this review, the Israeli Opera venue coordinate in several session rows was found to equal the Cameri coordinate, despite the separate municipal GIS venue record locating the Opera elsewhere. Those old Opera lot distances must not be used as verified associations.

A prospective pre-event plan was prepared for nine Dec 10 sessions from the verified schedule, using venue coordinates from municipal GIS venue records and 94 provider-mapped parking coordinates: `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/prospective_event_study_plan_checkpoint04.csv` (1,536 rows; SHA-256 `443f646a7aacecea4f0493c9c30a1759df2a885f99b1e02cb25f618ba76db08a`). It has 51 event/treated-lot pairs and 205 geographically selected control candidates. The 90–60, 60–30 and 30–0 minute pre-event windows are populated. For events without a verified runtime, during and post-event times remain null and are marked blocked. Candidate controls are not claimed to be unaffected or statistically matched; another event, a disruption, or route/access condition may affect them.

The plan uses the existing 600-second GIS collector only. No second poller or database event-ingestion pipeline was added. Historical matched event outcomes are insufficient, so no causal effect or event penalty is estimated. Weather influence remains zero.

Municipal GIS layer 853 yielded 79 disruption records in the prior source snapshot, 49 with typed restriction fields. Current artifacts identify nearest lots, but a nearby disruption is not proof of route intersection or parking-entrance blockage. No route-specific intersection, traffic delay, demand diversion, or entrance closure has been verified. Traffic and access stay null. The existing AWS routing integration remains the only route source in scope; no paid traffic call was made.

## 5. Occupancy persistence / decay

The rebuilt analysis uses fetched-time target samples, manifest-declared `real_gis` rows only, and issue times every ten minutes. It reports independent local issue dates, four conditional state probabilities, Brier, balanced accuracy, class balance, day-level results, and per-lot metrics where `n≥30` and at least three local dates exist. Common-cohort intersection across all ten horizons is empty; the two-day 2,880-minute sample limits its overlap with shorter horizons. The history has only 2–4 local issue dates per horizon, below the predeclared eight-day threshold for day-block confidence intervals. Intervals are therefore unavailable. The nonmonotonic 1,440/2,880-minute accuracy must not be read as recovery of predictability.

| Horizon | Examples | Lots | Issue days | Availability rate | Persistence accuracy | Persistence Brier | Balanced accuracy | P(avail at target | available now) | P(avail at target | full now) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10m | 10,254 | 54 | 4 | 89.07% | 96.48% | 0.0352 | 0.9114 | 98.07% | 16.37% |
| 20m | 10,028 | 54 | 4 | 89.03% | 95.49% | 0.0451 | 0.8874 | 97.54% | 20.92% |
| 30m | 9,588 | 54 | 4 | 89.09% | 94.62% | 0.0538 | 0.8658 | 97.09% | 25.14% |
| 60m | 8,937 | 54 | 4 | 89.16% | 93.48% | 0.0652 | 0.8351 | 96.44% | 30.43% |
| 120m | 7,322 | 54 | 4 | 89.73% | 91.93% | 0.0807 | 0.7925 | 95.77% | 39.82% |
| 180m | 6,300 | 54 | 4 | 90.63% | 91.44% | 0.0856 | 0.7628 | 95.59% | 45.95% |
| 360m | 4,037 | 54 | 4 | 90.76% | 90.07% | 0.0993 | 0.7045 | 94.54% | 53.74% |
| 720m | 3,882 | 54 | 3 | 89.36% | 83.67% | 0.1633 | 0.6271 | 92.15% | 71.29% |
| 1,440m | 3,447 | 54 | 3 | 86.28% | 86.19% | 0.1381 | 0.7226 | 92.45% | 50.30% |
| 2,880m | 1,731 | 54 | 2 | 93.24% | 92.72% | 0.0728 | 0.7786 | 97.09% | 52.98% |

Protected reproducibility output: `transition_research_checkpoint04.csv`, SHA-256 `4340c0e5d8acd7e9f8131642b1c438becf06ba5ccc61b26a1e1a2656205c3c8d`.

## 6. Tournament and experimental 48-hour artifact

Chronological splits use train/validation/calibration/holdout, with the existing 120-minute embargo. All available 12 candidates are scored on identical eligible rows per horizon: always-available, global empirical, per-lot empirical, weekday/hour empirical, recency-weighted, hierarchical-smoothed, persistence, seasonal mean, Markov, logistic regression, random forest and histogram gradient boosting. Validation selects the model; calibration is separate; holdout is used once. Candidate baselines were added without changing the release gate.

| Horizon | Examples | Train / validation / calibration / holdout | Validation-selected model | Best validation baseline | Selected holdout Brier | Baseline holdout Brier | Brier skill vs selected baseline | Holdout availability rate |
|---:|---:|---:|---|---|---:|---:|---:|---:|
| 10m | 10,264 | 3,520 / 162 / 2,806 / 2,052 | Markov | Markov | 0.01828 | 0.01828 | 0.0000 | 91.13% |
| 30m | 9,599 | 3,344 / 162 / 2,645 / 1,836 | HGB | Markov | 0.03030 | 0.02648 | -0.1442 | 90.69% |
| 60m | 8,947 | 3,020 / 54 / 2,591 / 1,782 | Markov | Markov | 0.03738 | 0.03738 | 0.0000 | 90.52% |
| 120m | — | — | unsupported | — | — | — | — | — |

For 10m, persistence holdout Brier was 0.01505 (better than validation-selected Markov); 30m persistence was 0.02914; 60m persistence was 0.04115. The validation-selected model is not a proven holdout winner. Availability prevalence is about 90–91%, so high availability PR-AUC is class-imbalance-sensitive; the holdout spans only two local days, and overlapping lot/time rows are dependent. Do not infer release readiness, causal gains, or reliable confidence intervals from these experiments. Full Brier, log loss, both class PR-AUCs, calibration error and false availability/unavailability metrics are in the protected `tournament_checkpoint04.json` (SHA-256 `1040925d968cf075cfb4423b79811399b2f20120b7ddf02caed1f684a6f26af9`).

The research-only artifact `/Users/alon/.just4park-backups/prediction-v3-checkpoint-04-staging/experimental-v3/` contains three immutable mode-0600 model files, checksums, dataset/schema checksums and a 48-hour 10-minute grid. Issue time is `2026-12-09T07:38:07.638653Z`; the training cutoff is `2026-12-03T13:39:29.992094Z`. The candidate probabilities are available only at exact 10/30/60-minute horizons for 54 fresh binary lots (162 estimates). The other 15,390 grid rows are null and marked unsupported. Validated forecast rows: **0**. The 10-minute model's probability range across the 54 lots is 0.0156–0.9967; 30-minute 0.1012–0.9942; 60-minute 0.0640–0.9935. These are candidate scores, not verified lot outcomes.

The 10-model-candidate output file SHA-256 is `bc80c81809d0f09c69de1e36533a113377412ed6edbda3aaa77bd9382f98abef`; metadata is `experimental_forecast_48h_checkpoint04.json` (SHA-256 `a549aa4c624ec3a8f728101254344752b471368f807860f863b7a6ed45a88a3d`). The selected-lot chart is `selected_lot_forecast_checkpoint04.svg` (SHA-256 `35e008e2b1f3d7bc06f2f0926d50c00681f5efa9c774d7da1547dfa5e39b1746`) with 10 lots, hourly historical availability, current occupancy and 10/30/60-minute candidate points. Event and closure overlays are explicitly unknown. No forecast was written to the database or served to Search V2.

## 7. Registry, shadow, ETA and test status

- Research model serialization, model IDs, horizon binding, feature schema hash, normalized dataset hash, training cutoff and SHA-256 are present in protected manifests. New writes are exclusive and mode 0600; tests verify no overwrite and reject post-issue context rows. This is an offline artifact registry only.
- Durable model registry/restart-safe serving loader is absent. `prediction.shadow_forecasts` is not present in the checked-in active Alembic schema; shadow ledger helpers have no verified runtime call site, and no real outcomes were persisted or matched. No migration or shadow write was executed.
- Search V2 already has candidate-specific `arrival_at` and protects validated-real forecasts. The research estimates above are not wired into ranking or UI; the production release gates are unchanged. Current owner frontend/navigation/search edits were preserved and not changed as part of this checkpoint.
- Final expanded regression command, using `/Users/alon/.config/just4park/prediction-v3-test-2026-12-09.env` and `JUST4PARK_DATABASE_CLASS=test`, was:

  ```text
  .venv/bin/pytest -q --tb=short tests/prediction_service tests/public_lots_service/test_forecast_training.py tests/public_lots_service/test_context_forecast.py tests/public_lots_service/test_occupancy_provider.py tests/public_lots_service/test_gis_client.py tests/public_lots_service/test_gis_freshness.py tests/test_gis_poller.py tests/test_export_occupancy.py tests/test_database_target_guard.py tests/test_database_safety.py
  ```

  Result: **246 passed in 53.86 seconds**, 0 failures, no skips. Test target identity is guarded by `tests/database_safety.py` and `scripts/database_target_guard.py`.
- `.venv/bin/ruff check .` passed; targeted `.venv/bin/ruff format --check` passed for 11 changed Python files; `git diff --check` passed. Final verified code HEAD: `41219db3f1e900c049bcf505b075c3fb2f106b80`.

## 8. Corrected PRED task register

| ID | Original scope | Checkpoint 04 status | Evidence / remaining blocker |
|---|---|---|---|
| PRED-001 | Existing implementation audit | GREEN | Prior audits preserved; lifecycle findings updated here. |
| PRED-002 | Historical recovery and consolidation | GREEN | 168,736→37,812 identities; explicit provenance classes and manifest v2. |
| PRED-003 | Continuous 600-second GIS ingestion | YELLOW | Effective Compose interval verified; stale image, failures and no durable alerts; weekend readiness RED. |
| PRED-004 | Data quality and AS-OF integrity | GREEN | Poll freshness separated from provider status duration; fetched-time labels and regression coverage. |
| PRED-005 | External source research | YELLOW | Official schedule snapshot and source limitations recorded; source refresh/ingestion pipeline absent. |
| PRED-006 | Event model and ingestion | RED | Discovery/registry files exist; no repeatable persistent event ingestion, revisions or cancellations. |
| PRED-007 | Spatial-temporal event impact | YELLOW | Prior association artifact and prospective plan; Opera coordinate discrepancy; no integrated features or effect estimates. |
| PRED-008 | Traffic and road closures | RED | 79 disruptions, 49 typed; no route intersection, entrance-access confirmation or traffic measurement. |
| PRED-009 | Feature engineering | YELLOW | AS-OF temporal features and null-safe closure field; event/road/geographic feature joins remain absent. |
| PRED-010 | Statistical event-impact research | RED | No matured matched control outcomes; prospective collection plan only. |
| PRED-011 | Current occupancy decay | YELLOW | Ten-horizon descriptive table; no common all-horizon cohort or independent-block CI. |
| PRED-012 | Baselines and tournament | YELLOW | 12 candidates, chronological evaluation and holdout metrics; short history and no consistent candidate gain. |
| PRED-013 | Experimental 48-hour forecasting | YELLOW | 162 10/30/60-minute research estimates; 15,390 null unsupported rows; none validated. |
| PRED-014 | Registry and shadow mode | YELLOW | Checksummed protected offline model files; durable registry/shadow DB lifecycle missing. |
| PRED-015 | ETA and Search V2 | YELLOW | Arrival contract and gate exist; experimental model is not integrated or user-facing. |
| PRED-016 | End-to-end testing | GREEN for listed local regression suite | 246 passed; Ruff and diff checks passed. This was not a full repository-wide suite. |
| PRED-017 | Owner decision gate | EMPTY | Decisions below remain with owner; no model activation requested or applied. |

## 9. Owner decisions and next safe steps

1. Approve a maintenance window to rebuild and replace the one stale `gis-poller` container, or keep collecting with the current image until reviewed. Keep its effective interval exactly 600 seconds.
2. Decide whether manifest-declared CSV rows are acceptable for continued internal experimentation while the 9,287 DB labels remain quarantined. None of the model probabilities are release-ready on current evidence.
3. Resolve lineage for archived DB snapshots if original provider payloads/revisions can be recovered; determine the 51 absent IDs from provider history/tombstones before changing their inventory state.
4. Confirm whether to add an Alembic-backed model registry/shadow store in a separate reviewed task; that work requires a validated isolated target, migration and rollback plan.
5. Do not infer event penalties or closure/access effects from the current proximity data. Confirm venue/session coordinates and candidate controls, then collect outcomes through the existing 600-second collector before estimating an effect.

No production forecast activation, model weight finalization, database schema change, runtime update, or cloud resource creation occurred.
