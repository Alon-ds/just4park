# Parking Search and Forecast Integration Audit

Date: 2026-12-07
Scope: isolated `codex/prediction-search-integration` worktree based on canonical `integration/canonical-5199` at `80785990fe7bb035f8db5eafbf6e663456c79c53`; PR #82 source reviewed at `4bbc9aabad782604b15665cc78770bd0a7c12bde`.

## Existing request flow

Search V2 selects public-lot candidates in PostgreSQL, then calculates driving and walking routes for a bounded shortlist. It computes each candidate's parking arrival from an explicit arrival override or departure plus that candidate's driving duration. The verified tariff registry and deterministic pricing calculator price that same candidate arrival and exit window. Unknown prices remain unavailable and hard budgets fail closed.

Before this change, the route queried occupancy using the request-level arrival/departure before routing. That conflated present occupancy with a future search and could not associate an arrival-time prediction with each candidate's routed ETA. Ranking used the occupancy tier only. The response contained no separate current-observation and prediction objects.

The new flow reads current occupancy at issuance time, routes candidates, and calls the batch prediction service with `(lot_id, issued_at, candidate parking arrival)`. The current reading and candidate forecast are returned separately. Candidate-specific arrival remains the timestamp used by the existing pricing path. Only release-gate-approved `validated_real` probabilities are passed into ranking; disabled, shadow, and synthetic values do not affect production ranking.

## PR #82 reconciliation

PR #82 was reviewed and selectively reused. Its prediction research, serving, release-diagnostics, and candidate forecast contract are retained. A full merge was attempted in this isolated worktree and aborted after it exposed conflicts in Search V2, migrations, navigation, and tests. Those conflicts overlap newer canonical work or unrelated ownership. No migration, pricing module, navigation implementation, geocoding change, or unrelated PR #82 change was copied.

## Prediction and model readiness

The serving modes are `disabled`, `synthetic_demo` (development only), `shadow`, and `validated_real`. Supported model horizons are 15, 30, 60, and 120 minutes; no interpolation or extrapolation is used. Shadow probabilities are not user-facing. Synthetic responses carry a fixture source and explicit limitations. Real predictions require a trusted horizon-specific model registration and a passing release gate.

No trained, calibrated, horizon-specific production artifact is registered. The read-only occupancy audit recorded 105,844 raw rows but only 25,344 unique observations after duplicate collapse, 94 inventory lots, 55 lots with at least one usable availability label, 7 dates, and 57.3% expected hourly slot coverage. The 28-day and 70% coverage thresholds are not met. The exploratory persistence evaluation had 62 15-minute pairs and no matured 30-, 60-, or 120-minute examples; it was in-sample and overconfident. Production inference must remain disabled.

## Context provider status

`services/prediction_service/sources.py` is a discovery registry, not an operational provider graph. Tel Aviv GIS layer 970 supplies the existing occupancy feed. Other registered GIS layers, Hebcal, Habima, Cameri, Heichal HaTarbut, and data.gov.il have no active ingestion adapters in this branch; registry entries default to disabled. The offline `context_forecast` expects caller-supplied verified context and labels its output as a heuristic demand index, not availability probability. Event point-in-time helpers exist but are not wired to Search V2. Weather integration is excluded by repository policy. No municipal event, venue, closure, or holiday observations are currently joined to candidate forecasts.

## Verification performed

- Prediction serving unit tests, ranking tests, the candidate-ETA Search V2 handler test, and the synthetic 02:00 Search V2 handler test: 53 passed. The 02:00 test uses a frozen clock, a fixture lot, a fresh AVAILABLE observation, and synthetic probability `0.0`; the response preserves 0.0 and keeps current status AVAILABLE. These handler tests use a fake session and do not access a database or live provider.
- Frontend component, comparison, and SearchPage tests: 49 passed.
- Mocked Playwright Search V2 journeys on Chromium and mobile Safari: 4 passed, including current/future separation, 0% rendering, synthetic labeling, and comparing two candidate lots.
- Frontend TypeScript build check (`npx tsc -b`): passed.
- Frontend ESLint: zero errors; three existing SearchPage hook-ref cleanup warnings.
- No full PostgreSQL-backed route suite, browser E2E, production model, or live provider was exercised. Tests using the repository's DB fixture were not run because that fixture drops and recreates its configured database, and this worktree has no verified disposable DB target.

## Remaining integration work

- Validate candidate-specific route ETA through a database-backed Search V2 request in an explicitly disposable database.
- Implement and verify permitted point-in-time calendar/event/closure adapters before using contextual features.
- Obtain at least 28 days and 70% hourly coverage, train/evaluate chronological holdouts, calibrate probabilities, complete independent review, and register validated artifacts before production activation.
- Connect the shared pricing service after its canonical contract is published; pricing files were not edited here.
- Run isolated PostgreSQL and browser E2E coverage for mixed forecast values, current/future separation, ranking, and comparison.
