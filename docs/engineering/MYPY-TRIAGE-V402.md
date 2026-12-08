# Mypy triage V4 checkpoint 002

## Reproduction

- CI command: `.venv/bin/mypy services/ --ignore-missing-imports` — passed, 0 errors in 112 source files.
- Broader local inventory before type-only cleanup: `.venv/bin/mypy services/ tests/ --ignore-missing-imports` — 109 errors in 16 test files (188 source files checked).
- After independent test fixes, the same broader command reports 68 errors in 2 test files. CI scope remains clean.
- Baseline comparison: the same broader command ran against an archive of `origin/main` at `c3e817d95c09a4d52de1cb6413e92b5f9e048345`; it produced the same 109 errors. Comparing normalized `(file, message, error code)` records found 0 new and 0 resolved diagnostics on local HEAD `80785990fe7bb035f8db5eafbf6e663456c79c53`.

The broader command is diagnostic only and is not the repository CI typecheck. CI typechecks `services/`, not `tests/`.

## Classification

- Production code: 0 errors under the CI command.
- Test code after fixes: 68 errors, all reproduced on current `origin/main` baseline.
- New integration regressions: 0 normalized diagnostics.
- Existing baseline errors remaining: all 68. The 41 independent errors removed in this checkpoint were also present on `origin/main`.
- Active PR ownership: 67 diagnostics in `tests/public_lots_service/test_pricing.py` are in the pricing test area owned by active PR #93; unchanged in this checkpoint.
- Search overlap: one header typing diagnostic remains in `tests/public_lots_service/test_lots_search.py`; left unchanged because the parking search UI/API work is active.
- PR #102 routing paths: no diagnostics in the broad local output; no routing files changed.
- Independent diagnostics fixed: 41 across AI fixtures/tests, integration fixture wiring, Lambda module test doubles, marketplace test-only session and params typing, ranking fixtures, tariff test parametrization, production guard tests, and seed demo tests.

## File inventory

| File | Before | Now | Classification |
| --- | ---: | ---: | --- |
| `tests/ai_service/fakes.py` | 3 | 0 | Fixed test-double annotations and numeric input conversion |
| `tests/ai_service/test_golden_live.py` | 2 | 0 | Fixed golden-case typing |
| `tests/ai_service/test_graph_polish.py` | 1 | 0 | Added optional call-ID narrowing |
| `tests/ai_service/test_rag.py` | 1 | 0 | Added optional count narrowing |
| `tests/ai_service/test_tool_routing.py` | 1 | 0 | Typed golden tool-call arguments |
| `tests/ai_service/test_tools.py` | 5 | 0 | Typed JSON tool arguments and retriever signature |
| `tests/integration/conftest.py` | 4 | 0 | Used explicit dataclass constructor fields |
| `tests/lambda_gis_poller/test_handler.py` | 3 | 0 | Typed dynamic module attributes through pytest monkeypatch |
| `tests/marketplace_service/test_bookings.py` | 1 | 0 | Replaced invalid `None` with unbound test session |
| `tests/marketplace_service/test_listings.py` | 4 | 0 | Typed query params and used an unbound test session |
| `tests/public_lots_service/test_lots_search.py` | 1 | 1 | Active search overlap; unchanged |
| `tests/public_lots_service/test_pricing.py` | 67 | 67 | Active PR #93 area; unchanged |
| `tests/public_lots_service/test_ranking_v2.py` | 5 | 0 | Typed CandidateV2 test factory |
| `tests/public_lots_service/test_tariff_registry.py` | 1 | 0 | Used typed dataclass updates |
| `tests/test_production_guard.py` | 9 | 0 | Used Pydantic validation for dynamic settings fixture |
| `tests/test_seed_demo.py` | 1 | 0 | Replaced invalid `None` with unbound test session |

The final full diagnostic output is retained at `/tmp/just4park-all-mypy-v402-final3.txt`; the baseline output is at `/tmp/just4park-main-mypy-v402.txt`.
