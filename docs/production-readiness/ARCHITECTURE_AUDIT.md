# Architecture Audit

Scope: `main` @ `086a0b8`. Evidence is code reading plus the green test/lint/mypy runs (see SCORECARD).

| ID | Area | Finding | Sev | Status |
|---|---|---|---|---|
| ARC-01 | Service boundaries | All services share one database and one `services.shared.models` package. Boundaries are logical only; a schema change is a fleet-wide change. Acceptable for MVP. | P3 | accepted |
| ARC-02 | Inter-service auth | ai-service forwards the caller's own bearer token to downstream services (`agent/context.py`), so downstream authorization applies. cv-edge/gate use `X-Internal-Key` with `hmac.compare_digest` (`routes/lots.py:62`). Good. | - | VERIFIED (READ) |
| ARC-03 | Error handling | Central `AppError` + handlers (`shared/errors.py`), tests in `test_error_handlers.py`. Booking races mapped from constraint names to 409. Good. | - | VERIFIED |
| ARC-04 | Process-local state | Rate-limit buckets (`shared/middleware.py`), LangGraph `InMemorySaver` conversation state (`ai_service/agent/graph.py:37`) and CV run state are in-process. Breaks with >1 replica/worker and is lost on restart. | P2 | OPEN |
| ARC-05 | `assert` for runtime checks | `assert` used in `graph.py:130`, `appeals.py:238`, `bookings.py:59` (bandit B101). Stripped under `python -O`; use explicit checks. | P3 | OPEN |
| ARC-06 | Async I/O | CV inference and OpenCV are CPU/blocking; service runs `--workers 1`. Offloading approach not audited. | P3 | NOT VERIFIED |
| ARC-07 | Dev-tool drift | CI pins `ruff==0.8.6`; a newer ruff (0.16.9, found preinstalled on the audit host) reformats `tests/appeals_service/test_extraction.py`. Pinning works as intended; do not upgrade silently. | P3 | informational |
| ARC-08 | Watch items from CLAUDE.md | (1) snapshot retention: `prune_old_snapshots` + `prune_occupancy_snapshots.py` + systemd timer exist. (2) search: distance computed in SQL (`routes/lots.py:99`) and occupancy batched via `get_occupancies`. (3) GIS capacity: `_to_capacity` defensive conversion exists. The "known watch items" text in CLAUDE.md is partly stale. | - | READ |
| ARC-09 | Mock payment | Bookings create a `Payment` with provider `"mock"`; there is no PSP integration, webhook or refund path. | P1 (for production with money) | OPEN |

Resource cleanup/SOLID: services follow route -> service -> model layering consistently; no cyclic imports found (mypy clean, 105 files). No evidence of deadlocks; booking path takes a single row lock (`with_for_update` on listing) before checks, which is the safe order.
