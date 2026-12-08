# Prediction Model Validation Status

Date: 2026-12-07

## Decision

**Not ready for production.** Keep `PREDICTION_MODE=disabled` and `PREDICTION_RELEASE_GATE_PASSED=false`. There is no registered model artifact or independent validation evidence sufficient to serve a real availability probability.

## Available data evidence

The read-only audit recorded 105,844 raw occupancy rows and 25,344 unique `(lot_id, observed_at, source, status)` observations after duplicate collapse. The inventory contains 94 lots; 55 had at least one usable availability label and 39 had none. The measured interval spans seven dates, includes all weekday types and all local hour bins, but only 57.3% expected lot-hour slots are covered. The maximum per-lot observation gap was about 30.5 hours.

The gate requires at least 28 real training days and 70% hourly coverage, plus chronological holdout improvement, calibration, all weekday types, and independent review. Day count and coverage fail today. `CLOSED` remains a distinct operational state rather than a binary unavailable label.

## Evaluation evidence and limits

An exploratory 15-minute persistence baseline used 62 selected observation pairs. Reported Brier score was 0.0323, log loss 1.1142, PR-AUC 0.9808, 10-bin ECE 0.0323, and false-availability rate 0.0385. The pairs were in-sample, selected by interval and known statuses, small, and the 0/1 persistence scores were overconfident. This is a diagnostic only, not a validated model. No matured examples were available for 30, 60, or 120 minutes.

The 02:00 scenario is a deterministic synthetic contract test with 0% probability. It verifies that zero survives serialization and is not confused with null, and that current AVAILABLE occupancy remains separate. It is not model evidence and cannot affect production ranking.

## Required before release

1. Reach the data volume and coverage thresholds using real, eligible observations with deterministic deduplication and point-in-time fetch provenance.
2. Build future availability labels without treating closures, unknowns, samples, or gaps as binary targets.
3. Compare persistence and seasonal baselines against candidate models on chronological, purged holdouts for every supported horizon.
4. Calibrate and report Brier, log loss, PR-AUC, reliability, coverage, and false-availability risk with sample counts.
5. Complete independent review, register versioned artifacts, and satisfy every release-gate field before enabling serving.
