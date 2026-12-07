# Open pull request reconciliation

Snapshot 2026-12-04. Comparison base is PR #72 commit `9c27a4238d894a9a794564ec41fa2a0aca1ca78e`.
Ahead and behind counts refer to this integration commit. A conflict check uses Git's merge simulation and leaves the branches untouched. An empty test or migration section means no incoming path in that category since the merge base.

| PR | Head | Ahead | Behind | Status on its own base | Checks reported | Integration conflicts |
| --- | --- | ---: | ---: | --- | --- | --- |
| [#53](https://github.com/Alon-ds/just4park/pull/53) | `ef7651f0` | 2 | 108 | CLEAN | CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 4 |
| [#54](https://github.com/Alon-ds/just4park/pull/54) | `625b2a5d` | 8 | 110 | CLEAN | CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 6 |
| [#55](https://github.com/Alon-ds/just4park/pull/55) | `86d0ac9e` | 2 | 108 | DIRTY | No CI conclusion reported | 5 |
| [#56](https://github.com/Alon-ds/just4park/pull/56) | `1ae47c22` | 0 | 103 | CLEAN | CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 0 |
| [#57](https://github.com/Alon-ds/just4park/pull/57) | `bdeb5b73` | 2 | 108 | CLEAN | CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 4 |
| [#58](https://github.com/Alon-ds/just4park/pull/58) | `c1a7eaf5` | 0 | 101 | CLEAN | No CI conclusion reported | 0 |
| [#60](https://github.com/Alon-ds/just4park/pull/60) | `d1cd9ab0` | 4 | 108 | CLEAN | CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 0 |
| [#61](https://github.com/Alon-ds/just4park/pull/61) | `3c5049db` | 7 | 108 | CLEAN | CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 0 |
| [#62](https://github.com/Alon-ds/just4park/pull/62) | `8a864853` | 8 | 108 | CLEAN | CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 13 |
| [#63](https://github.com/Alon-ds/just4park/pull/63) | `7587e93d` | 0 | 119 | DIRTY | No CI conclusion reported | 0 |
| [#64](https://github.com/Alon-ds/just4park/pull/64) | `590dd1cb` | 1 | 108 | CLEAN | CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 2 |
| [#65](https://github.com/Alon-ds/just4park/pull/65) | `b5a4f66d` | 1 | 108 | CLEAN | CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 0 |
| [#67](https://github.com/Alon-ds/just4park/pull/67) | `882295ae` | 4 | 125 | DIRTY | No CI conclusion reported | 17 |
| [#68](https://github.com/Alon-ds/just4park/pull/68) | `5c42aac5` | 2 | 119 | CLEAN | No CI conclusion reported | 6 |
| [#69](https://github.com/Alon-ds/just4park/pull/69) | `669348c7` | 2 | 101 | CLEAN | No CI conclusion reported | 6 |
| [#70](https://github.com/Alon-ds/just4park/pull/70) | `fff7304b` | 11 | 43 | UNSTABLE | CI failure, CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 5 |
| [#71](https://github.com/Alon-ds/just4park/pull/71) | `33a09d44` | 3 | 108 | UNSTABLE | CI failure, CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 4 |
| [#72](https://github.com/Alon-ds/just4park/pull/72) | `9c27a423` | 0 | 0 | UNSTABLE | CI in_progress, CI success, Integration verification (real dependencies) in_progress, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 0 |
| [#73](https://github.com/Alon-ds/just4park/pull/73) | `582c62fc` | 2 | 20 | CLEAN | CI success, Integration verification (real dependencies) skipped, Integration verification (real dependencies) success | 0 |
| [#74](https://github.com/Alon-ds/just4park/pull/74) | `8a99cc87` | 1 | 12 | UNKNOWN | No CI conclusion reported | 1 |

## PR #53 — feat(api): expose conservative parking price quotes

Head `ef7651f037756655de7234657f75fd4958d86ac7` on `codex/pricing-api`, targeting `main`.

- Incoming functionality. First unauthenticated price endpoint proposal and request/response schema.
- Retained or overlapping functionality. Candidate supplies the authenticated price quote and tests nullable exact totals.
- Disposition. Retire once the canonical endpoint and review are accepted.
- Incoming non-merge commits with equivalent patches excluded. `ef7651f0`, `272e5868`
- Migration path differences. None.
- Test path differences. `M tests/public_lots_service/test_lots_search.py`, `M tests/public_lots_service/test_pricing.py`
- Simulated conflict details. Merge conflict in services/public_lots_service/routes/lots.py | Merge conflict in services/public_lots_service/services/pricing.py | Merge conflict in services/shared/schemas/pricing_contract.py | Merge conflict in tests/public_lots_service/test_pricing.py

## PR #54 — fix(geo): typed geolocation service with manual origin fallback (GEO-01–GEO-12)

Head `625b2a5d362137af5bc9fc5cefa85b7694d280e1` on `fix/geolocation-origin-fallback`, targeting `main`.

- Incoming functionality. Origin fallback variants and a divergent geolocation test set.
- Retained or overlapping functionality. Candidate already keeps typed GPS failure, manual selection, map origin and saved origin.
- Disposition. Port only a demonstrated uncovered case. IP location is outside approved origin accuracy.
- Incoming non-merge commits with equivalent patches excluded. `625b2a5d`, `bf6383d1`, `cd48ffa5`, `cf5b31fe`, `900efa2c`, `5f4976a0`, `c0d6322c`
- Migration path differences. None.
- Test path differences. `A frontend/src/hooks/useGeolocation.test.ts`, `A frontend/src/lib/geolocation.test.ts`, `M frontend/src/pages/SearchPage.test.tsx`, `A tests/public_lots_service/test_pricing.py`
- Simulated conflict details. Merge conflict in frontend/src/i18n/he.ts | Merge conflict in frontend/src/lib/geolocation.ts | Merge conflict in frontend/src/pages/SearchPage.test.tsx | Merge conflict in frontend/src/pages/SearchPage.tsx | Merge conflict in services/public_lots_service/services/pricing.py | Merge conflict in tests/public_lots_service/test_pricing.py

## PR #55 — fix(pricing): fail-closed tariff provenance, billing precision, weekend span, frontend contract

Head `86d0ac9e7eb674f7245eef559d613fa67700af87` on `codex/pricing-api-fixes`, targeting `codex/pricing-api`.

- Incoming functionality. Price precision, provenance and weekend fixes against the older pricing branch.
- Retained or overlapping functionality. Candidate now checks stay-wide effective dates and bills elapsed time precisely.
- Disposition. Supersede after exact-head acceptance.
- Incoming non-merge commits with equivalent patches excluded. `86d0ac9e`, `272e5868`
- Migration path differences. None.
- Test path differences. `M tests/public_lots_service/test_lots_search.py`, `M tests/public_lots_service/test_pricing.py`
- Simulated conflict details. Merge conflict in frontend/src/lib/pricing-contract.ts | Merge conflict in services/public_lots_service/routes/lots.py | Merge conflict in services/public_lots_service/services/pricing.py | Merge conflict in services/shared/schemas/pricing_contract.py | Merge conflict in tests/public_lots_service/test_pricing.py

## PR #56 — feat(ranking): smart parking ranking V2 — journey time, walking, pricing, recommendations

Head `1ae47c22506e7867b4c59ea37300471d2b09731b` on `codex/smart-parking-ranking-v2`, targeting `main`.

- Incoming functionality. Original public Search V2 ranking.
- Retained or overlapping functionality. Ranking tests, scores and request models are present in the candidate.
- Disposition. Eligible for owner-approved closure after reviewing behavior.
- Incoming non-merge commits with equivalent patches excluded. None.
- Migration path differences. None.
- Test path differences. None.
- Simulated conflict details. None.

## PR #57 — feat(pricing): expose local public-lot price quotes

Head `bdeb5b7335467caaf3f8581a2c3263a664e5672b` on `codex/pricing-api-ui`, targeting `main`.

- Incoming functionality. Earlier standalone price-quote route with local tariff fallback.
- Retained or overlapping functionality. Candidate shares its calculation with Search V2 and returns unavailable for unsupported tariffs.
- Disposition. Supersede after checking retaining callers and exact-head evidence.
- Incoming non-merge commits with equivalent patches excluded. `bdeb5b73`, `fbe65c58`
- Migration path differences. None.
- Test path differences. `M frontend/src/pages/SearchPage.test.tsx`, `M tests/public_lots_service/test_pricing.py`
- Simulated conflict details. Merge conflict in frontend/src/pages/SearchPage.test.tsx | Merge conflict in frontend/src/pages/SearchPage.tsx | Merge conflict in services/public_lots_service/routes/pricing.py | Merge conflict in tests/public_lots_service/test_pricing.py

## PR #58 — feat(search): V2 SearchPage integration — INT-001 through INT-022

Head `c1a7eaf51736749bb3c9034f900d392fe5f05bb0` on `codex/search-v2-integration-v2`, targeting `codex/smart-parking-ranking-v2`.

- Incoming functionality. Frontend Search V2 initial integration.
- Retained or overlapping functionality. Search V2 recommendations, partial responses and time fields remain in the candidate.
- Disposition. Eligible for owner-approved closure after reviewing behavior.
- Incoming non-merge commits with equivalent patches excluded. None.
- Migration path differences. None.
- Test path differences. None.
- Simulated conflict details. None.

## PR #60 — docs: centralize engineering backlog and agent coordination

Head `d1cd9ab01a93a16ab9a47333a0bf0b251a6efadc` on `docs/engineering-task-board`, targeting `main`.

- Incoming functionality. Canonical NEXT-001 through NEXT-060 and coordination workflow.
- Retained or overlapping functionality. The integration execution plan links to the authoritative task board and workflow.
- Disposition. Keep documentation PR open for owner review.
- Incoming non-merge commits with equivalent patches excluded. `d1cd9ab0`, `ec644259`, `5060e5c4`, `c6a6646b`
- Migration path differences. None.
- Test path differences. None.
- Simulated conflict details. None.

## PR #61 — docs(product): establish UI/UX design system and visual references

Head `3c5049db9e7293da8ed8a9dbeb4d667a21de0b91` on `docs/product-ui-ux`, targeting `main`.

- Incoming functionality. Product spec, mockups, visual tokens and UI prototype.
- Retained or overlapping functionality. Candidate uses the product contracts and retains the UI/UX skill.
- Disposition. Keep documentation PR open for owner review.
- Incoming non-merge commits with equivalent patches excluded. `3c5049db`, `af638681`, `f37386b4`, `dc5ccacb`, `4b0a292e`, `46352efe`, `a3c0c1d5`
- Migration path differences. None.
- Test path differences. None.
- Simulated conflict details. None.

## PR #62 — feat(prediction): DS-007/DS-008/DS-022/DS-023/DS-024 — pipeline corrections, synthetic lab, Israeli calendar

Head `8a864853cfa8f1c1eb7efbd951a06f22057ce3c3` on `codex/advanced-prediction-research-v2`, targeting `main`.

- Incoming functionality. Calendar, tournament, quality and synthetic research report.
- Retained or overlapping functionality. Earlier collection and release gates exist in the candidate. The new tournament is research only.
- Disposition. Keep research separate and review temporal evidence before any model candidacy.
- Incoming non-merge commits with equivalent patches excluded. `8a864853`, `28a6b981`, `965da5e9`, `6e67753d`, `7d9b38b2`, `a52b2691`, `75a622f6`, `f0badcba`
- Migration path differences. None.
- Test path differences. `A tests/prediction_service/test_calendar.py`, `M tests/prediction_service/test_features_and_gates.py`, `A tests/prediction_service/test_forecast.py`, `A tests/prediction_service/test_pipeline_v2.py`, `A tests/prediction_service/test_quality.py`, `A tests/prediction_service/test_run_experiment_script.py`, `A tests/prediction_service/test_synthetic.py`, `A tests/prediction_service/test_tournament_protocol.py`, `M tests/test_export_occupancy.py`
- Simulated conflict details. Merge conflict in .claude/skills/just4park-ui-ux/SKILL.md | Merge conflict in .claude/skills/just4park-ui-ux/references/acceptance-tests.md | Merge conflict in .claude/skills/just4park-ui-ux/references/accessibility-checklist.md | Merge conflict in .claude/skills/just4park-ui-ux/references/component-contracts.md | Merge conflict in .claude/skills/just4park-ui-ux/references/design-system.md | Merge conflict in .claude/skills/just4park-ui-ux/references/functional-checklist.md | Merge conflict in .claude/skills/just4park-ui-ux/references/github-workflow.md | Merge conflict in .claude/skills/just4park-ui-ux/references/scoring-rubric.md | Merge conflict in .claude/skills/just4park-ui-ux/references/visual-review-checklist.md | Merge conflict in docs/engineering/execution-plan.md | Merge conflict in frontend/src/api/services.ts | Merge conflict in frontend/src/components/RecommendedLotCard.tsx | Merge conflict in frontend/src/pages/SearchPage.tsx

## PR #63 — feat(ui/personalization): search, saved locations, routine v2, map selection (CL-001–003)

Head `7587e93d8e79909faa25c03af18287b3af53a15f` on `worktree-claude+pr1-smart-search-ui`, targeting `main`.

- Incoming functionality. Initial search UI, map selection and routine updates.
- Retained or overlapping functionality. Candidate retains the search, marker and personalization contracts with later concurrency fixes.
- Disposition. Eligible for owner-approved closure after reviewing behavior.
- Incoming non-merge commits with equivalent patches excluded. None.
- Migration path differences. None.
- Test path differences. None.
- Simulated conflict details. None.

## PR #64 — feat(tariff): verified tariff registry with operator-specific rules (NEXT-012)

Head `590dd1cbafa9750f72c0320c915b077a4ffa1c0b` on `codex/tariff-registry`, targeting `main`.

- Incoming functionality. Operator-specific registry prototype and placeholder lot entries.
- Retained or overlapping functionality. Candidate retains the registry structure with evidence and effective-date gates. Placeholder entries are unverified.
- Disposition. Retain useful rule research. Exclude placeholder tariffs from exact prices.
- Incoming non-merge commits with equivalent patches excluded. `590dd1cb`
- Migration path differences. None.
- Test path differences. `A tests/public_lots_service/test_tariff_registry.py`
- Simulated conflict details. Merge conflict in services/public_lots_service/services/tariff_registry.py | Merge conflict in tests/public_lots_service/test_tariff_registry.py

## PR #65 — audit: production readiness report + JWT secret length guard

Head `b5a4f66de416057acbdb950f39f20f1b15adaebd` on `audit/production-readiness-2026-12`, targeting `main`.

- Incoming functionality. Readiness audit and a JWT secret length guard.
- Retained or overlapping functionality. Production already rejects missing and development secrets. The proposed minimum-length behavior needs a separate auth review.
- Disposition. Evaluate deployment compatibility and rotate affected secrets before changing the minimum.
- Incoming non-merge commits with equivalent patches excluded. `b5a4f66d`
- Migration path differences. None.
- Test path differences. `M tests/test_jwt_secret_guard.py`, `M tests/test_production_guard.py`
- Simulated conflict details. None.

## PR #67 — fix(ui): resolve PR63 contract and persistence findings

Head `882295ae498786fa40c71b7048bce6828e6e79f7` on `codex/pr63-findings`, targeting `worktree-claude+pr1-smart-search-ui`.

- Incoming functionality. Saved-location atomic upserts and Search V2 contract corrections.
- Retained or overlapping functionality. Candidate retains atomic conflict handling, PostgreSQL persistence tests and canonical request validation.
- Disposition. Review patch-specific gaps before owner disposition.
- Incoming non-merge commits with equivalent patches excluded. `882295ae`, `abb039be`, `b4f06d2b`, `eb21d70e`
- Migration path differences. `A alembic/versions/c7d8e9f01234_saved_locations_and_routine_enabled.py`
- Test path differences. `M frontend/src/components/AddressInput.test.tsx`, `M frontend/src/components/RoutinesPanel.test.tsx`, `M frontend/src/lib/suggestion.test.ts`, `M frontend/src/pages/SearchPage.test.tsx`, `D tests/shared/test_pricing_contract.py`, `A tests/user_service/test_saved_locations.py`
- Simulated conflict details. Merge conflict in frontend/src/api/services.ts | Merge conflict in frontend/src/components/AddressInput.tsx | Merge conflict in frontend/src/components/OriginSelector.tsx | Merge conflict in frontend/src/components/RoutinesPanel.test.tsx | Merge conflict in frontend/src/components/RoutinesPanel.tsx | Merge conflict in frontend/src/components/SavedLocationsPanel.tsx | Merge conflict in frontend/src/lib/suggestion.test.ts | Merge conflict in frontend/src/pages/SearchPage.test.tsx | Merge conflict in frontend/src/pages/SearchPage.tsx | Merge conflict in frontend/src/types/index.ts | Merge conflict in services/shared/models/user.py | services/shared/schemas/pricing_contract.py deleted in 882295ae498786fa40c71b7048bce6828e6e79f7 and modified in 9c27a4238d894a9a794564ec41fa2a0aca1ca78e.  Version 9c27a4238d894a9a794564ec41fa2a0aca1ca78e of services/shared/schemas/pricing_contract.py left in tree. | Merge conflict in services/shared/schemas/user.py | Merge conflict in services/user_service/routes/saved_locations.py | Merge conflict in services/user_service/services/routines.py | Merge conflict in services/user_service/services/saved_locations.py | Merge conflict in tests/user_service/test_saved_locations.py

## PR #68 — fix(personalization): preserve canonical routines and slots

Head `5c42aac51b1c50199fda765ab13e00bf15a6136c` on `codex/cx-canonical-personalization`, targeting `worktree-claude+pr1-smart-search-ui`.

- Incoming functionality. Routine-origin and enabled-window suggestion checks.
- Retained or overlapping functionality. Candidate validates routine origin pairs and respects enabled schedules and DST.
- Disposition. Keep open for targeted behavior comparison.
- Incoming non-merge commits with equivalent patches excluded. `5c42aac5`, `5ec6bf25`
- Migration path differences. None.
- Test path differences. `M frontend/src/lib/suggestion.test.ts`, `M tests/user_service/test_routines.py`, `M tests/user_service/test_saved_locations.py`
- Simulated conflict details. Merge conflict in frontend/src/lib/suggestion.test.ts | Merge conflict in frontend/src/lib/suggestion.ts | Merge conflict in services/shared/schemas/user.py | Merge conflict in services/user_service/services/routines.py | Merge conflict in services/user_service/services/saved_locations.py | Merge conflict in tests/user_service/test_routines.py

## PR #69 — fix(search): enforce verified budget and route policy

Head `669348c7c2c4d857f5f51a2c87685ba93b0ea73c` on `codex/cx-search-v2-hardening`, targeting `codex/search-v2-integration-v2`.

- Incoming functionality. Search V2 verified budget, shared route policy and exact departure.
- Retained or overlapping functionality. Candidate uses the same route policy and strict budget, with separate opt-in unknown prices.
- Disposition. Supersede after contract comparison and owner approval.
- Incoming non-merge commits with equivalent patches excluded. `d10170eb`
- Migration path differences. None.
- Test path differences. `M tests/public_lots_service/test_navigation.py`, `M tests/public_lots_service/test_pricing.py`, `M tests/public_lots_service/test_ranking_v2.py`
- Simulated conflict details. Merge conflict in services/public_lots_service/routes/lots.py | Merge conflict in services/public_lots_service/routes/navigation.py | Merge conflict in services/public_lots_service/services/pricing.py | Merge conflict in services/shared/config.py | Merge conflict in tests/public_lots_service/test_navigation.py | Merge conflict in tests/public_lots_service/test_pricing.py

## PR #70 — feat(ui-sprint): Phase 1 — search UX, routines v2, host windows, chat, profile

Head `fff7304b493b4a1c3dcad6ed5ab74818ce33b83f` on `claude/ui-sprint-phase1`, targeting `main`.

- Incoming functionality. Remaining provider-neutral UI recovery, route splitting and acceptance tests.
- Retained or overlapping functionality. Candidate retained the host, profile, search and routines base and recovered ErrorBoundary, lazy routes, a loading state and four test suites.
- Disposition. Port only demonstrated gaps. Supersede the incomplete older browser journey with maintained journeys.
- Incoming non-merge commits with equivalent patches excluded. `fff7304b`, `6defe8c4`, `3fc67843`, `cebfff09`, `35c6732f`, `88b63393`, `53f9b1ea`, `92aabc63`, `c65ed3df`, `83f68a4f`, `d8242a92`
- Migration path differences. None.
- Test path differences. `A frontend/e2e/journey-search-booking.spec.ts`, `M frontend/src/components/ChatWindow.test.tsx`, `A frontend/src/components/RecommendedLotCard.test.tsx`, `A frontend/src/components/SavedLocationsPanel.test.tsx`, `M frontend/src/pages/BookingPage.test.tsx`, `A frontend/src/pages/ChatPage.test.tsx`, `A frontend/src/pages/ProfilePage.test.tsx`
- Simulated conflict details. Merge conflict in frontend/src/App.tsx | Merge conflict in frontend/src/components/ChatWindow.test.tsx | Merge conflict in frontend/src/components/ErrorBoundary.tsx | Merge conflict in frontend/src/components/RecommendedLotCard.test.tsx | Merge conflict in frontend/src/components/SavedLocationsPanel.test.tsx

## PR #71 — feat(booking): host-approved requests (integration review)

Head `33a09d44ea4e849ba12a882bd41dcdecf356f17e` on `codex/booking-requests-phase2`, targeting `main`.

- Incoming functionality. Host request booking and approval revalidation on its own migration branch.
- Retained or overlapping functionality. Candidate has pending, approve, decline, cancel and expire with one migration lineage and PostgreSQL concurrency tests.
- Disposition. Keep separate branch open pending migration and feature-flag review.
- Incoming non-merge commits with equivalent patches excluded. `33a09d44`, `abd31f79`
- Migration path differences. `A alembic/versions/c4d5e6f7a8b9_booking_requests.py`
- Test path differences. `M tests/marketplace_service/test_bookings.py`
- Simulated conflict details. Merge conflict in services/marketplace_service/routes/bookings.py | Merge conflict in services/marketplace_service/services/bookings.py | Merge conflict in services/shared/models/booking.py | Merge conflict in tests/marketplace_service/test_bookings.py

## PR #72 — Integration: canonical search, booking requests and migration recovery

Head `9c27a4238d894a9a794564ec41fa2a0aca1ca78e` on `codex/integration-merge-readiness`, targeting `main`.

- Incoming functionality. Canonical integration candidate.
- Retained or overlapping functionality. Reference used for the comparisons.
- Disposition. Keep draft pending independent review and acceptance.
- Incoming non-merge commits with equivalent patches excluded. None.
- Migration path differences. None.
- Test path differences. None.
- Simulated conflict details. None.

## PR #73 — [CI ONLY - DO NOT MERGE] Marketplace availability typecheck fix

Head `582c62fc0415443435ea09fa0263596ff38bd337` on `codex/chatgpt-availability-typecheck-fix`, targeting `main`.

- Incoming functionality. CI-only direct interval containment and verified decimal serialization.
- Retained or overlapping functionality. Candidate applies interval containment with typed proposed windows and preserves original persistence.
- Disposition. Keep as historical CI evidence. Withhold from merge.
- Incoming non-merge commits with equivalent patches excluded. `582c62fc`, `aacb41e8`
- Migration path differences. None.
- Test path differences. None.
- Simulated conflict details. None.

## PR #74 — fix(test): align extraction test with bedrock default + ruff format

Head `8a99cc8731aa4ed2daba6ace03bb7dbc63bede92` on `claude/fix-ci-extraction-test`, targeting `codex/integration-merge-readiness`.

- Incoming functionality. Fixes previously failing provider expectation and Ruff formatting.
- Retained or overlapping functionality. Candidate fixes the same CI failures with an explicit manual default. The expected Bedrock behavior differs.
- Disposition. Review for owner-approved closure as superseded.
- Incoming non-merge commits with equivalent patches excluded. `8a99cc87`
- Migration path differences. None.
- Test path differences. `M tests/appeals_service/test_extraction.py`
- Simulated conflict details. Merge conflict in tests/appeals_service/test_extraction.py
