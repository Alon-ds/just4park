# Arrival forecast integration record — 2026-12-06

## API contract

Search V2 now returns `current_occupancy` and `arrival_forecast` as separate objects. The prior `availability` and `arrival_prediction` keys remain as compatibility mirrors. The forecast includes status, probability, issue and target timestamps, elapsed horizon, exact supported model horizon, model version, source, limitations, and an unavailable reason. The horizon starts at issue time and ends at each candidate's routed parking arrival.

Validated model windows are 15, 30, 60, and 120 minutes. A routed time within 30 seconds of one of these integer minute windows uses that window to account for route timestamp seconds. Other horizons abstain; no interpolation or extrapolation is performed. Synthetic demo fixtures are limited to those windows too. Production probabilities require the existing release gate and a trusted horizon-specific model registration. No model is currently registered.

Shadow predictions use a clearly labeled persistence baseline from fresh, known `AVAILABLE` or `FULL` live observations. The API returns `status: shadow`, `probability_available: null`, and an explicit non-user-facing limitation. The separate `prediction.shadow_forecasts` table records the internal score, model version, issue/target times and later outcome. GIS ingestion attaches only fresh known live observations; unknown, stale, sampled, and limited states do not become labels. Evaluation reads matured outcomes and reports each horizon separately.

## Isolated acceptance evidence

- Demo search ran through the current FastAPI Search V2 route against a task-owned PostgreSQL database with deterministic mock routing. Three candidate lots had distinct parking-arrival timestamps. The configured mock route produced an approximately 120-minute horizon for each (rounded horizon 120; distinct arrival timestamps at second precision).
- A separate `just4park_shadow_demo` database was migrated independently. It contains 94 copied public-lot records and one latest live occupancy snapshot per lot, copied from the local source in a read-only transaction. An authenticated request returned three recommendations with actual current `AVAILABLE` occupancy, candidate-specific parking arrival, ranking score, and a `shadow` forecast whose probability was null. Five eligible predictions were recorded in the isolated ledger; the other shortlisted arrivals were unsupported or lacked usable live occupancy. No writes went to the source occupancy database.
- The API reported prices as unavailable because the demo/source tariff provenance is not verified. The pricing and ranking stages ran; no fixture tariff was presented as a verified price.
- Disabled-mode Search V2 returned null probability and `prediction provider is disabled` in the previous isolated API exercise. Recheck against exact current head before final browser acceptance.
- `/v1/lots/forecast-readiness` returns sanitized per-horizon blockers and current ledger metrics. `/v1/lots/forecast-evaluation` returns research-only metrics, never user-facing probabilities.

## Exploratory real-observation shadow baseline

The source PostgreSQL query was run read-only. It selected 62 historical `live` observation pairs across 54 lots: issue time is the first observation's fetch time; target is issue time plus 15 minutes; the next known `AVAILABLE` or `FULL` observation is used only when its provider observation time is 15 to less than 20 minutes after issue and its fetch lag is no more than 15 minutes. The persistence baseline predicts probability 1 for current `AVAILABLE` and 0 for current `FULL`. Predictions and realized outcomes were written only to the isolated shadow ledger.

| Horizon | Model | Matured samples | Positive rate | Brier | Log loss | PR-AUC | Calibration error (10-bin ECE) | False availability rate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 15 min | `persistence-baseline-v1` | 62 | 0.8065 | 0.0323 | 1.1142 | 0.9808 | 0.0323 | 0.0385 |
| 30 min | none | 0 | — | — | — | — | — | — |
| 60 min | none | 0 | — | — | — | — | — | — |
| 120 min | none | 0 | — | — | — | — | — | — |

These are exploratory in-sample diagnostics for a persistence baseline, not model validation. The pair selection is not a chronological holdout, metrics are not independently reviewed, the sample is small and selected by interval/known status, and the 0/1 baseline is overconfident (log loss 1.1142). It does not meet the production release gate. Do not use these values to activate forecasts or claim calibrated real-world prediction.

## Release blockers

- The local occupancy audit contains 7 dates and 57.3% hourly lot-slot coverage, below the existing 28-day and 70% gate thresholds.
- No chronological holdout, independent review, calibrated real model, or horizon-specific validated artifact is registered.
- No matured real-observation samples were collected at 30, 60, or 120 minutes.
- The local feed has irregular intervals and stale/unknown lots; future work must report issue-time coverage and label delays by horizon.
- Validated price provenance is absent for these demo candidates.

No paid provider requests, production forecast activation, deployment, or merge occurred.
