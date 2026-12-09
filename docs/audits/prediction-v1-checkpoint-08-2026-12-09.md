# Just4Park Prediction V1 — Checkpoint 08

Date: 2026-12-09 (Asia/Jerusalem)

## Scope and Git state

This report closes the rolling forecast grid and fresh occupancy analysis. It does not claim local runtime activation.

- Checkout: `/Users/alon/just4park`; branch: `devloper`.
- Reviewed HEAD: `18f8b7315c55535fc2a669f0ec45594bca2c75f5` (matches the branch state observed for this checkpoint).
- Working tree is dirty with concurrent local edits in the frontend, Appeals service/tests and public-lots pricing. They are preserved and were not edited for this report.
- Grid generator implementation: commit `eec5dc3`; registry and shadow worker implementation: commit `1fb0e8a`.
- Checkpoint 08 forecast artifacts: [CSV](prediction-v1-rolling-grid-checkpoint08-2026-12-09.csv), [JSON](prediction-v1-rolling-grid-checkpoint08-2026-12-09.json). SHA-256: CSV `e690886445e8b34b5f5d02c9d8bbb593a76a0ed0c20ae2ace7e7c70f6d192791`; JSON `553fe1fc7f8afb96c518d87c6bf2143ec18341156632ecc17ca6204b7f594a32`.

## Frozen model and live occupancy

- Artifact: `parking-availability-v1`, version `1.0.0`; SHA-256 `6888f6a838a6b64d52157f29c2d75c2b4c3149ebc6e6aca8b0cb2d4563874216`.
- Dataset SHA-256: `a06628d913bd8ee3ad4ee8801d7b1c7dedc19f94d3941b9fcc9db8da0555e093`; 11,277 manifest-declared research observations; training cutoff `2026-12-03T13:35:25.496777+00:00`; 54 supported lots.
- No retraining or coefficient changes were made. The frozen occupancy weights are 10m 45%, 20m 37.5%, 30m 30%, 60m 15%, 90m 10%, 120m 5%, and 180m+ 0%. Nearest 10-minute half-up rounding and exact ETA preservation remain in effect.
- At issuance `2026-12-09T10:56:05.048563+00:00`, the read-only live query found 54 eligible lots: 35 AVAILABLE, 7 LIMITED, 12 FULL. `fetched_at` age was approximately 184 seconds at cohort level; all were within the 600-second freshness threshold. Provider status-change time is a different clock and can be older. Fresh current occupancy contributed through 120 minutes; its configured contribution is zero at 180 minutes and beyond.

## 48-hour rolling grid

- 54 lots × 288 ten-minute slots = 15,552 rows; 11,340 supported, 4,212 null; coverage 72.9167%.
- Dec 9: 3,564/3,564 supported. Dec 10: 7,776/7,776 supported. Dec 11: 0/4,212 supported.
- All 4,212 abstentions state: `insufficient weekend history; Friday/Saturday is not inferred from workdays`. Historical fallback levels: 2,983 supported at level 3; 8,357 at level 4; 4,212 abstentions at level 5.
- `evaluated_forecasts=0`; coverage is not accuracy; `validated_for_production=false`; no production probability is populated.
- Ten per-lot charts: [tlv_10](prediction-v1-rolling-charts-checkpoint08-2026-12-09/tlv_10.svg), [tlv_11](prediction-v1-rolling-charts-checkpoint08-2026-12-09/tlv_11.svg), [tlv_12](prediction-v1-rolling-charts-checkpoint08-2026-12-09/tlv_12.svg), [tlv_13](prediction-v1-rolling-charts-checkpoint08-2026-12-09/tlv_13.svg), [tlv_14](prediction-v1-rolling-charts-checkpoint08-2026-12-09/tlv_14.svg), [tlv_15](prediction-v1-rolling-charts-checkpoint08-2026-12-09/tlv_15.svg), [tlv_16](prediction-v1-rolling-charts-checkpoint08-2026-12-09/tlv_16.svg), [tlv_167](prediction-v1-rolling-charts-checkpoint08-2026-12-09/tlv_167.svg), [tlv_17](prediction-v1-rolling-charts-checkpoint08-2026-12-09/tlv_17.svg), [tlv_170](prediction-v1-rolling-charts-checkpoint08-2026-12-09/tlv_170.svg).

## Runtime, registry and worker state

- The active service was still an older image with `PREDICTION_MODE=disabled`, `PREDICTION_RELEASE_GATE_PASSED=false`, and no V1 or registry modules. The active database remained at `b7c9d1e4f602`, without `occupancy_snapshots.collection_cycle_id` or durable registry/shadow tables.
- Registry and worker code exists in the checkout, but registration was not persisted and the worker remained disabled. The worker implementation uses a PostgreSQL transaction advisory lock, immutable issue times, deduplicating forecast keys and bounded retries; its scheduler is external at a 600-second cadence. No live shadow rows or prospective evaluations were created.
- The tested browser result in Checkpoint 08 used mocked API responses and is not evidence of the active website request path.

## Test evidence carried forward

These are Checkpoint 08 recorded results, not rerun while writing this report:

- Focused backend/database safety suite: 285 passed.
- Frontend suite: 296 passed; TypeScript and production build passed.
- Playwright: 2 passed across Chromium and WebKit with mocked API responses.
- Broad suite: 1,019 passed, 6 AI live-test failures (`Invalid bearer token`), 31 Appeals setup errors because `APPEALS_ISOLATED_TEST_DATABASE_URL` was unset, 4 skipped. The suite was not green.

## Activation and rollback

Activation needs two separate owner approvals: first for a protected active DB backup and migration; then for replacing only `public-lots-service`. Keep `PREDICTION_RELEASE_GATE_PASSED=false`, the artifact mount read-only, and shadow writes disabled until their separate approval. Before service replacement, preserve the old image/configuration, verify exact Compose project and DB readiness, then recreate only the backend service. Roll back by restoring the prior service image/configuration only; do not restart PostgreSQL or the GIS collector as part of backend rollback. A DB downgrade is not an automatic rollback after any registry/forecast rows exist; use a reviewed forward-recovery plan then.

## PRED-001–017

| ID | Status | Checkpoint 08 finding |
|---|---|---|
| PRED-001 | YELLOW | Implementation audited; active image predates V1. |
| PRED-002 | GREEN | Manifest-declared training data and model checksums recorded. |
| PRED-003 | YELLOW | Collector interval configured for 600 seconds; runtime replacement and sustained reliability remain open. |
| PRED-004 | GREEN | Fetch freshness is distinct from provider status-change time. |
| PRED-005 | YELLOW | Event plan exists; ongoing source refresh is absent. |
| PRED-006 | RED | Durable event revision/cancellation ingestion absent. |
| PRED-007 | YELLOW | Event context does not affect V1 probabilities; no effect estimate. |
| PRED-008 | RED | Route/entrance closure integration is absent. |
| PRED-009 | YELLOW | Temporal V1 features exist; contextual joins remain partial. |
| PRED-010 | RED | No matured matched event/control outcomes. |
| PRED-011 | YELLOW | Configured decay policy is implemented; independent validation is absent. |
| PRED-012 | YELLOW | No prospective tournament/calibration evidence. |
| PRED-013 | YELLOW | Full research grid exists; no accuracy metrics. |
| PRED-014 | YELLOW | Registry/worker code exists; registration and persisted forecasts remain absent. |
| PRED-015 | YELLOW | Active Search V2 integration and candidate-specific live ETA remain unverified. |
| PRED-016 | YELLOW | Recorded focused/browser checks pass; broad suite has failures/setup errors. |
| PRED-017 | EMPTY | No owner activation or production approval recorded; release gate remains closed. |
