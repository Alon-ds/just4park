# Search V2 prediction integration contract

Status: verified against committed `devloper` code at `fd7de05` on 2026-12-09. This document
describes the boundary for the separate prediction-development session. It does not authorize
changes to serving algorithms, datasets, model weights, collection state, or release gates.

## Candidate inputs

- Search V2 creates one `PredictionRequest` per routed candidate that has a known parking
  arrival time. The request carries that candidate's `lot_id`, the UTC forecast issue time,
  and an aware UTC `target_arrival_time`.
- With a supplied origin and routing enabled, each shortlisted candidate receives its own
  Amazon Location driving route. The exact provider duration is retained in `driving` and is
  used to derive that candidate's parking arrival as departure plus route duration.
- An explicit `arrival_at` is the driver's manual parking-arrival time and takes precedence
  over the derived candidate arrival. It is passed as the prediction target without snapping
  to another minute or model horizon.
- If neither manual arrival nor a successful candidate driving route establishes parking
  arrival, no prediction request is sent for that candidate. Search still returns its parking
  result with prediction unavailable.

## Prediction behavior

- `forecast_issue_time` and `target_arrival_time` remain full timezone-aware timestamps.
  Minute-resolution targets are accepted; the server computes the exact elapsed minutes and
  reports the rounded public horizon separately.
- The currently supported model horizons are 15, 30, 60, and 120 minutes. A target must be
  within 30 seconds of one of those horizons to use that model. Unsupported horizons abstain
  with no probability; do not round or interpolate them into a supported model horizon.
- `validated_real` results are user-facing only when the server mode is `validated_real`, the
  release gate is passed, a trusted serving model is registered for the horizon, the result
  status is `validated_real`, and its probability is within `[0, 1]`. The HTTP request cannot
  register a model or change the gate.
- The current Search V2 caller invokes `predict_availability_batch` without a validated model
  registry. In `disabled` mode the result is unavailable, but the exception boundary also
  keeps search operational if prediction serving fails.

## Evidence separation

- `availability` / `current_occupancy` describe present occupancy evidence and keep their
  own source, observation time, freshness, and confidence.
- `arrival_prediction` describes a future target time and carries its own status, probability,
  issue time, target time, horizon, model version, and limitations. It must not replace or
  relabel current occupancy.
- Walking duration, distance, and geometry are independent Amazon Location pedestrian-route
  outputs. If provider geometry is unavailable, walking distance stays unavailable; do not
  substitute straight-line distance.
- Provider or prediction failure is represented as unavailable/degraded data. It is not a
  reason to fabricate travel duration, occupancy probability, or current status.

## Required integration checks before enabling a model

1. Preserve the request's `lot_id` and exact `target_arrival_time` for every candidate.
2. Cover manual arrival and route-derived per-lot arrival independently.
3. Assert unsupported horizons and missing candidate arrival return unavailable.
4. Assert disabled or failing prediction does not suppress parking recommendations.
5. Assert current occupancy and future prediction remain separate in API and UI.
6. Keep model registration, calibration, validation, and release-gate approval in the
   prediction-development and owner-review process; Search V2 integration must not bypass it.
