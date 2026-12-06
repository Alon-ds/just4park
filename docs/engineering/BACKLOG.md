# just4park - canonical engineering backlog

Baseline: 2026-12-02. This is the canonical scope for the 60 NEXT tasks in the MVP completion program. Previous task IDs are aliases to reconcile, not extra work or extra progress credit. Live status and claims are maintained in the coordination issue referenced by WORKFLOW.md; PRs and CI are evidence. Do not mark tasks complete merely because this document exists.

## Scope and execution order

Local-first; no CV/camera changes or camera features/labels in forecasting, no weather integration, no production model activation, no cloud deployment/new paid operations, no destructive data operations, and no merges without owner approval. Amazon Location is the existing navigation provider. Independent review by the other agent is required. Follow AGENTS.md / CLAUDE.md and relevant repo skills. Keep scope narrow; perform P0 work first, independent research in parallel only when paths do not conflict. Dependencies below are task IDs; a dependency may be satisfied by independently verified existing implementation, not just a status label. Numeric dependencies refer to NEXT IDs (e.g. 001 = NEXT-001).

## Engineering stabilization (P0)

| ID | Task | Dependencies | Acceptance evidence |
| --- | --- | --- | --- |
| NEXT-001 | Repository synchronization | - | Inspect all worktrees, open PRs, current heads, local changes and task claims; identify overlaps and preserve work. |
| NEXT-002 | Fix geolocation CI regression | 001 | Fix unused mock arguments and keep correct Geolocation typing; full frontend lint, tests, typecheck and build pass on current PR #54 head. |
| NEXT-003 | Consolidate pricing | 001 | Reconcile #53/#55/#57; one canonical service, nullable totals, verified tariff evidence, correct billing, and preserved useful UI. |
| NEXT-004 | Resolve PR dependencies | 001 | Document dependency graph, resolve conflicts without discarding unique work; prepare approved merge order for #53-#58. |
| NEXT-005 | Review Search V2 | 004 | Audit #58 against #56, actual code, acceptance criteria and exact-head CI; identify incomplete work and fix regressions. |
| NEXT-006 | Reconcile progress tracker | 001 | Map T001-T080, S2, GEO/LOC, PRICE, RANK, PERSONAL, INT, MVP, DS to these NEXT IDs; preserve prior evidence, remove double-counting. |
| NEXT-007 | Isolated PostgreSQL tests | 001 | Resolve local credential mismatch using disposable test DB; apply migrations and run route tests without touching historical data. |
| NEXT-008 | Integration baseline | 002,003,004,005,007 | Record compatible branch heads, setup commands, smoke tests and local startup; no merge without owner approval. |

## Complete search MVP (P0)

| ID | Task | Dependencies | Acceptance evidence |
| --- | --- | --- | --- |
| NEXT-009 | Origin resolution | 002 | Device, manual, map and explicitly selected saved origin; optional approximate IP with opt-in and confirmation; no fabricated origin. |
| NEXT-010 | Real address search | 009 | Resolve Hebrew/English Israeli addresses, landmarks, house numbers via existing Amazon Location architecture; verified API contracts, mocks until billable authorization. |
| NEXT-011 | Map origin and destination | 009 | Independent pin selection, movement and confirmation; search works without GPS or geocoding. |
| NEXT-012 | Verified tariff registry | 003 | Authoritative operator-specific source, effective dates/version, billing units, increments, day/night/weekend/cap rules; unsupported rules stay unavailable. |
| NEXT-013 | Candidate-specific ETA | 008,009 | Driving and walking separated; candidate arrival precedes pricing; manual overrides and fixed-duration/fixed-exit semantics correct. |
| NEXT-014 | Budget enforcement | 003,012,013 | Apply max total agorot; unknown-price options not confirmed within budget; avoid N+1 and stale results. |
| NEXT-015 | Availability evidence | 005,013 | Separate observed, stale, closure, historical and validated forecast; no synthetic or unvalidated forecasts in production. |
| NEXT-016 | Recommendation UI | 005,013,014,015 | Show price/time/status/freshness/reasons and missing states; map selection/highlighting and RTL; private/public flows remain correct. |
| NEXT-017 | Provider controls | 013 | Server-side enablement, bounded fanout/concurrency/deadline, per-user limits, metrics, policy-compliant caching; no uncontrolled billable calls. |
| NEXT-018 | Search E2E | 008,009,010,011,012,013,014,015,016,017 | Browser E2E using mocks and isolated DB; GPS denied, manual/map origin, provider failure, unknown tariff, budget, override, private/public flows; distinguish live tests. |

## Data science and prediction (P0)

| ID | Task | Dependencies | Acceptance evidence |
| --- | --- | --- | --- |
| NEXT-019 | Fresh real-data export | 001 | Read-only GIS snapshot export, exclude camera records, row count/window/source/hash manifest; no large raw datasets in Git. |
| NEXT-020 | Correct data preparation | 019 | Canonical status/UTC, fetched_at, deterministic conflict quarantine, expected slots incl missing hours, Jerusalem DST, outages and row counts. |
| NEXT-021 | Real data statistics | 019,020 | Compute actual lot-level coverage, transition and duration distributions, autocorrelation, missingness and freshness; no invented statistics. |
| NEXT-022 | Synthetic City Lab | 021 | Compare Markov, semi-Markov and block bootstrap; empirical calibration only when supported; hypothetical scenarios clearly labelled. |
| NEXT-023 | Research datasets | 022 | Generate seeded 30/90-day five-minute scenarios, separate real/synthetic provenance, manifest and statistical checks. |
| NEXT-024 | Urban context | 020 | Verify holidays/eves, cultural and municipal events, closures, marathons, neighboring evidence; known_at timing and source validity; no weather/cameras. |
| NEXT-025 | Point-in-time features | 020,024 | Use only information known/fetched by issue time; causal rolling features; training-only eligibility and preprocessing. |
| NEXT-026 | Future targets | 020,025 | Define AVAILABLE/LIMITED vs FULL; CLOSED/UNKNOWN separate; 15/30/60/120 min targets with tolerance and no outage interpolation. |
| NEXT-027 | Model tournament | 025,026 | Persistence, seasonal, Markov, logistic, random forest, HGB; XGBoost only if justified; equivalent samples, chronological purged splits. |
| NEXT-028 | Calibration and metrics | 027 | Independent calibration and final holdout; Brier, log loss, PR-AUC, precision/recall, false availability, coverage; relative improvement (baseline-model)/baseline. |
| NEXT-029 | Model optimization | 028 | Meaningful validation-only iterations and ablations, latency/memory; choose simplest reliable model; final holdout untouched until selection. |
| NEXT-030 | Experimental inference and release gate | 029 | Typed contract, dataset/model hashes and evidence; real training >=28 days and all weekdays plus adequate coverage, calibration, reliability, review and explicit activation. Keep production forecasts disabled. |

## Personalization (P1)

| ID | Task | Dependencies | Acceptance evidence |
| --- | --- | --- | --- |
| NEXT-031 | Audit existing routines | 001 | Reuse existing models, endpoints, SearchPage, RoutinesPanel and suggestion logic. |
| NEXT-032 | Saved locations | 031,009 | Owner-scoped home/work/custom location CRUD with explicit consent; no GPS required. |
| NEXT-033 | Recurring journeys | 032 | Origin, destination, weekdays, departure, duration, preferences; Jerusalem local time and DST; additive migrations. |
| NEXT-034 | Proactive suggestions | 033 | Deterministic time-window matching, choice/dismissal, fill correct origin/destination and departure; no unsolicited paid calls. |
| NEXT-035 | Personalized ranking | 016,033 | Budget, radius, walking, parking kind and duration preferences; hard constraints remain binding. |
| NEXT-036 | Privacy controls | 032,034 | Opt-in history, deletion and disable controls, confirmed routine suggestions; no continuous tracking. |

## Legal AI appeals (P1)

| ID | Task | Dependencies | Acceptance evidence |
| --- | --- | --- | --- |
| NEXT-037 | Audit existing appeals | 001 | Review extraction, Bedrock, API, schema, UI, drafting and existing tests; preserve working functionality. |
| NEXT-038 | Duplicate upload prevention | 037 | Concurrency-safe per-user duplicate detection; open existing appeal, retain corrections and drafts; isolated PG tests. |
| NEXT-039 | Extraction verification | 037 | Authorized real fixtures and all expected fields; user-confirmed vs extracted distinct; no fabricated values. |
| NEXT-040 | Tel Aviv scope | 037 | Validate issuer/location/report type; reject or flag unsupported jurisdictions. |
| NEXT-041 | Verified legal corpus | 040 | Official law/municipality sources, URLs, dates, versions, jurisdiction; verify procedures/deadlines independently. |
| NEXT-042 | Grounded Legal RAG | 041 | Retrieve relevant law and procedure, trace sources, ask clarification or abstain when insufficient; no invented legal claims. |
| NEXT-043 | Hebrew appeal drafting | 039,042 | Structured Hebrew output, confirmed facts, no fictitious attachments or evidence, source evidence available; manual submission only. |
| NEXT-044 | Appeals E2E | 038,040,043 | Upload, extraction, confirmation, retrieval, draft, review/approval; deterministic tests and separate authorized live evidence. |

## System quality and reliability (P0/P1)

| ID | Task | Dependencies | Acceptance evidence |
| --- | --- | --- | --- |
| NEXT-045 | Architecture review | 008 | Review boundaries, ownership, contracts and duplicate services; document decisions. |
| NEXT-046 | API consistency | 045 | Typed validation, error conventions and compatibility; contract tests. |
| NEXT-047 | Security review | 045 | Auth/ownership, secrets, input validation, rate limits, location/document privacy; remediate confirmed issues. |
| NEXT-048 | Database performance | 007,045 | Measure query counts/plans/indexes, N+1, safe retention and migration tests in disposable DB. |
| NEXT-049 | Provider resilience | 045 | Test GIS, Routes, Bedrock, DB and optional source failures; graceful degradation and recovery. |
| NEXT-050 | Performance benchmarks | 018,045 | Measure search/ranking, database load, concurrent requests, provider calls; model latency if available. |
| NEXT-051 | Observability | 045 | Health/freshness, safe logs and metrics; no secrets, precise locations or sensitive ticket content. |
| NEXT-052 | Full regression suite | 045,046,047,048,049,050,051 | Run pinned Ruff/mypy/pytest/Alembic/PostgreSQL/Vitest/ESLint/TS/build/Playwright as relevant; report skips accurately. |

## Release readiness (P1)

| ID | Task | Dependencies | Acceptance evidence |
| --- | --- | --- | --- |
| NEXT-053 | Local MVP demonstration | 018,035,044 | Reproducible local startup and feature demo; explicitly identify experimental/unavailable features. |
| NEXT-054 | Environment configuration | 045 | Document required/optional settings and safe defaults; no secrets. |
| NEXT-055 | Backup and recovery | 048 | Test backup/restore in isolated environment, never against historical DB. |
| NEXT-056 | Deployment preparation | 052 | Review AWS architecture, migration order, deployment and rollback checklist; do not deploy. |
| NEXT-057 | Infrastructure cost estimates | 017,050 | Estimate based on actual request counts and verified pricing; distinguish measured/projected, no new resources. |
| NEXT-058 | Product acceptance | 053,052 | Verify MVP criteria against product specifications and real user flows; no false completion. |
| NEXT-059 | Independent review package | 052,058 | Architecture, PR dependency graph, tests, security/performance, risks; review by other agent on exact head. |
| NEXT-060 | Final MVP readiness report | 053,054,055,056,057,058,059 | Report verified features, blockers, CI, local status, real/synthetic research separately; request explicit release decision, no deployment. |

## Existing work and review anchors

- #48/#46/#38: merged prediction foundation; #49: merged read-only export; #51: merged driving ETA; #52: merged conservative pricing engine; #36: merged appeals regression work. These are evidence of partial implementation, not completion of every associated task.
- #53 pricing API (ef7651f0): CI green; #55 pricing fixes stacked on #53 (86d0ac9e): no checks found, conflicting; #57 alternate pricing UI/API (fbe65c58): backend failure and unsafe null-to-zero / implicit verification. Consolidate, do not merge competing implementations.
- #54 geolocation (cd48ffa): latest frontend lint failed on unused _fail/_opts; previous cf5b31f passed. #56 ranking (1ae47c2): required checks green; #58 search integration (c1a7eaf): no exact-head check runs found. Recheck all refs.
- #58 tracker reports map origin, IP fallback, full address resolution, verified tariffs, map highlighting and live AWS checks outstanding. Candidate-specific availability and hard-budget unknown-price behavior require actual review, not a completion label.
- Main's existing docs/engineering/execution-plan.md and branch-local trackers remain historical evidence. Do not overwrite them wholesale.
