# Parking Prediction Architecture

Date: 2026-12-07

## Serving path

Search V2 owns candidate selection and orchestration. It records an issue time, obtains current occupancy evidence at that time, calculates bounded per-candidate route estimates, and forms each target time from an explicit user arrival or the candidate's driving ETA. `predict_availability_batch` accepts one request per candidate and returns identity-preserving results keyed by lot ID. Unsupported horizons abstain. The response carries `current_occupancy` separately from `arrival_prediction`.

Prediction modes are fail-closed. `disabled` returns no probability. `synthetic_demo` is restricted to development and is visibly labelled as a fixture. `shadow` is not user-facing. `validated_real` needs both the release gate and a trusted registered model for the exact supported horizon. Only that mode can provide ranking probabilities. The search response's ranking score remains an ordering value, not a probability.

## Offline training and evaluation

`services/prediction_service/forecast.py` contains causal feature and target construction plus interpretable and tree-based candidate models. `tournament.py` evaluates candidates on chronological splits. Synthetic scenarios are research fixtures and are excluded from real-data training eligibility. `validation.py` enforces minimum data and release conditions. The API does not load a trained artifact in the current canonical source.

The existing evidence is insufficient for release: the local audit reports 7 dates, 57.3% expected hourly slot coverage, 55 lots with at least one usable label, and 39 lots with no usable availability label. The gate requires at least 28 training days, at least 70% hourly coverage, all weekdays, chronological holdout improvement, calibration, and independent review. It remains closed.

## Contextual features

Source registration and feature functions do not establish active ingestion. GIS 970 is the existing live occupancy source. Other GIS layers, Hebcal and venue sites are registered for discovery but have no active fetch, normalization, persistence, or Search V2 join in this implementation. `prediction_service.context` provides point-in-time event selection for already supplied records; there is no active event store/provider. `context_forecast` is an offline heuristic and cannot replace live status or issue calibrated availability probabilities. Weather integration remains out of scope under repository instructions.

Before adding any provider, document permission, endpoint, refresh/failure behavior, geographic coverage, effective/known timestamps, and retention. Every serving feature must have been available by `issued_at`; missing context remains missing and must not be inferred as zero event/weather impact.

## Current implementation limits

- No production model artifact is trained, calibrated, registered, or enabled.
- No active event, holiday, road closure, or weather adapter is connected to forecasts.
- Shadow outcome persistence exists in the selectively reviewed PR #82 material, but its migration and ledger wiring were not imported into this branch; do not assume shadow metrics are accumulating.
- Search V2's existing verified pricing path is preserved and still uses candidate arrival; integration with the shared pricing service is pending its contract.
