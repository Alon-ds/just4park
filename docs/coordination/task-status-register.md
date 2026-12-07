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
