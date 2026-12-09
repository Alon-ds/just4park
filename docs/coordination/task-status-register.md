# Task Status Register

**Updated:** 2026-12-07

Legend: GREEN = implemented and tested | RED = failed/blocked | EMPTY = incomplete

## Prediction Tasks (Claude-owned)

| ID | Task | Dev | Canonical |
|----|------|-----|-----------|
| 11 | Temporal integrity — observed_at upper bound | GREEN | EMPTY |
| 16 | Statistical prediction target defined | GREEN | EMPTY |
| 17 | Global empirical baseline | GREEN | EMPTY |
| 18 | Per-lot empirical baseline | GREEN | EMPTY |
| 19 | Weekday/hour baseline | GREEN | EMPTY |
| 20 | Recency-weighted estimation | GREEN | EMPTY |
| 21 | Model registry | GREEN | EMPTY |
| 22 | Hierarchical smoothing | GREEN | EMPTY |
| 23 | Shadow evaluation store | GREEN | EMPTY |
| 24 | Shadow outcome matching | GREEN | EMPTY |
| 25 | Brier score evaluation | GREEN | EMPTY |
| 29 | Calendar provider registration | GREEN | EMPTY |
| 30 | Event provider registration | GREEN | EMPTY |
| 31 | Weather provider — not integrated | EMPTY | EMPTY |
| 32 | Calendar data collection | EMPTY | EMPTY |
| 33 | Event data collection | EMPTY | EMPTY |
| 34 | Road closure collection | EMPTY | EMPTY |
| 35–43 | Context feature engineering | EMPTY | EMPTY |
| 129 | Historical data audit | GREEN | EMPTY |
| 130 | Data collection integrity | GREEN | EMPTY |
| 131 | Brier score fix (include FULL) | GREEN | EMPTY |
| 132 | Kish ESS calculation | GREEN | EMPTY |
| 133 | Temporal integrity tests | GREEN | EMPTY |
| 134 | Registry evidence gates | GREEN | EMPTY |
| 135 | DB-backed registry persistence | EMPTY | EMPTY |
| 136 | DB-backed shadow persistence | EMPTY | EMPTY |
| 137 | Shadow pipeline execution | EMPTY | EMPTY |
| 138 | Collection gap monitoring | GREEN | EMPTY |
| 139 | Model artifact versioning | GREEN | EMPTY |
| 142 | Poller health verification | GREEN | EMPTY |
| 143 | Weekend collection readiness | RED | EMPTY |

## Codex-owned Tasks

| ID | Task | Reported | Canonical |
|----|------|----------|-----------|
| Tariff persistence | Tariff DB and collection | Reported on `codex/pricing-release-validation` | EMPTY |
| Pricing engine | Verified pricing | Reported | EMPTY |
| Search V2 | Candidate-specific search | Reported on `codex/prediction-search-integration` | EMPTY |
| Frontend forecast | Null handling | EMPTY | EMPTY |
| Forecast ranking | Production gate | Reported | EMPTY |

## Shared Tasks

| ID | Task | Status | Notes |
|----|------|--------|-------|
| P0-a | Confidence ≠ probability | GREEN | Claude branch |
| P0-b | Forecast passthrough safety | GREEN | Release gate exists |
| Integration | Branch reconciliation | EMPTY | Requires manual merge |
| Review | Mutual review | EMPTY | Pending |

## Blockers

1. **RED — Task 143:** Weekend data collection not yet observed. Poller is running but no Fri/Sat/Sun data exists yet. Must run through at least one full weekend.
2. **EMPTY — Tasks 135-137:** DB persistence for registry and shadow requires Alembic migrations, coordinated with Codex.
3. **EMPTY — Tasks 31-43:** Context providers registered but no collection pipelines running.

## Codex pricing and Search V2 candidate status

This addendum maps only IDs in the pricing/search/prediction scope of the release
candidate. GREEN means the scoped implementation has local test evidence; RED
means the acceptance criterion is blocked or incomplete; EMPTY means the
canonical branch has not accepted the work. Development and canonical status
are independent. The older NEXT-001 through NEXT-060 ledger remains unchanged.

| IDs | Scope | Development | Canonical | Evidence or blocker |
|-----|-------|-------------|-----------|---------------------|
| 44-54, 141 | Search V2 candidate-arrival prediction contract and gating | GREEN for nullable probability, confidence separation, current/future separation and tests; RED for production model validation | EMPTY | Backend, UI, and Playwright fixtures pass; production gate remains closed. |
| 57-59, 144-146, 149-150 | Collect and verify real tariffs | RED | EMPTY | 145 lots reviewed; 0 verified calculable tariffs; GIS/operator discrepancy and entrance-sign evidence remain unresolved. |
| 60-62, 145 | Persistent, versioned tariff repository | GREEN | EMPTY | PostgreSQL insert, retrieval, version selection, update, idempotency, conflict behavior and migration round-trip tested locally. |
| 63-72, 147-148 | Deterministic pricing engine | RED for full requested rule coverage; GREEN for the supported subset | EMPTY | Hourly increments, fixed entry, grace period and supported caps pass. Tiered, first/additional-hour, calendar, day/night, weekend/holiday, discount and in-stay tariff changes remain unsupported. |
| 74-76 | Search V2 pricing integration | GREEN | EMPTY | Candidate-specific arrival/exit windows, budget filtering, shared resolver, isolated fixture tariffs, one batch tariff query for multiple lots. |
| 77-94 | Search result cards and lot comparison | GREEN | EMPTY | Null/0/100 forecast states, confidence/reliability, tariff provenance, current occupancy separation and RTL E2E covered. |

The overall candidate is **REQUEST_CHANGES** for canonical release. Local GREEN
rows do not imply merge, owner acceptance, live service integration, or canonical
status.

## Prediction V3 original task mapping — Checkpoint 04

Checkpoint 03 numeric labels drifted from the original Prediction V3 plan. The
mapping below restores PRED-001–017 without rewriting historical rows above.
Checkpoint evidence and blockers are recorded in
[`prediction-v3-checkpoint-04-2026-12-09.md`](../audits/prediction-v3-checkpoint-04-2026-12-09.md).

| Original ID | Scope | Checkpoint 04 status |
|---|---|---|
| PRED-001 | Existing implementation audit | GREEN |
| PRED-002 | Historical data recovery and consolidation | GREEN |
| PRED-003 | Continuous 600-second GIS ingestion | YELLOW; weekend readiness RED |
| PRED-004 | Data quality and AS-OF integrity | GREEN |
| PRED-005 | External data source research | YELLOW |
| PRED-006 | Event data model and ingestion | RED |
| PRED-007 | Spatial-temporal event impact | YELLOW |
| PRED-008 | Traffic and road closures | RED |
| PRED-009 | Feature engineering | YELLOW |
| PRED-010 | Statistical event impact research | RED |
| PRED-011 | Current occupancy decay | YELLOW |
| PRED-012 | Baselines and model tournament | YELLOW |
| PRED-013 | Experimental 48-hour forecasting | YELLOW |
| PRED-014 | Model registry and shadow mode | YELLOW |
| PRED-015 | ETA and Search V2 integration | YELLOW |
| PRED-016 | End-to-end testing | GREEN for listed local regression suite (246 passed; not full repository-wide) |
| PRED-017 | Owner decision gate | EMPTY |

This is a development checkpoint only. It does not imply owner acceptance,
production activation, or canonical release status.
