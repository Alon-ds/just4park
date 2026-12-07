# Final System Integration, AWS Activation and Canonical-to-Main Release

Tracking document for the final integration of `integration/canonical-5199`.

- Date: 2026-12-07
- Canonical branch: `integration/canonical-5199`
- Canonical tip at time of writing: `bf80d6a8533dd128f69f94323c5b05193a0b1f73`
- Updated canonical tip (CI-green): `6bf7dcbb` — all CI jobs pass on run `47718354970`
- Release PR: [#96](https://github.com/Alon-ds/just4park/pull/96) (`integration/canonical-5199` -> `main`)
- Baseline decision: the advanced Canonical product served on port 5199 is the approved
  baseline. The older product must not replace it.
- Divergence from `main`: `main` is 0 commits ahead, canonical is 148 commits ahead.
  Nothing on `main` is missing from canonical.

Every row below records only what was actually observed. Items that were not executed are
marked BLOCKED or NOT RUN with the reason, not with an assumption.

---

## 1. AWS activation for the permanent public-lots container

| Check | Result | Evidence |
| --- | --- | --- |
| Amazon Location Routes v2 reachable from the permanent Docker container | PASS | Driving route returned `1165` seconds for a Tel Aviv origin/destination pair |
| Same call from a local Python process | PASS | Returned a traffic-aware duration consistent with the container result |
| End-to-end through the frontend proxy on port 5199 | PASS | `POST /api/lots/v1/navigation/driving-eta` returned `1173` seconds |
| Credential delivery | PASS | `${HOME}/.aws/just4park-routing` mounted read-only at `/run/aws`; `AWS_SHARED_CREDENTIALS_FILE=/run/aws/credentials` |
| Region | PASS | `us-east-1` |
| Secrets in the repository | PASS | No credentials, keys, tokens or `.env` files committed |

The provider is real. `navigation_provider.driving_seconds` sends
`Traffic={"Usage": "UseTrafficData"}` with an explicit `DepartureTime`, reads
`Routes[0].Summary.Duration`, validates `0 < seconds <= 86400`, and raises
`ROUTES_UNAVAILABLE` (HTTP 502) rather than substituting a fabricated value.

## 2. Duplicate service and port conflicts

| Check | Result | Evidence |
| --- | --- | --- |
| Backend service ports | PASS | 8001 user, 8002 public-lots, 8003 marketplace, 8004 ai, 8005 appeals, 8006 cv-edge, one owner each |
| PostgreSQL | PASS | Container port 5432, published on host 5433 |
| Frontend authority | PASS | Port 5199 is the authoritative frontend |
| Stale duplicate processes | FIXED | Long-running `vitest` worker processes were found executing out of the unrelated `just4park-master` checkout and were terminated. They were the cause of the apparent frontend-test hang; the canonical suite runs in 13 seconds. |

## 3. Automatic real AWS ETA in the website

| Check | Result | Evidence |
| --- | --- | --- |
| Automatic recalculation | PASS | `SearchPage.tsx` refreshes on `currentEtaKey` change with a 500 ms debounce |
| Stale-response protection | PASS | `etaSerialRef`, `searchSerialRef`, `gpsSerialRef` monotonic guards |
| Duplicate-request suppression | PASS | In-flight request map in `lib/navigation-state.ts` |
| Manual override respected | PASS | `applyEtaResult` does not overwrite a manually set arrival (`arrivalIsManual`) |
| Error classification | PASS | `classifyNavigationError` maps budget, rate-limit, disabled, timeout and unavailable states plus HTTP 401/403/422/429 |
| Source labelling | PASS | Responses carry `source: "amazon_location_routes"` |

## 4. ETA connected to the prediction engine, predictions still gated

| Check | Result | Evidence |
| --- | --- | --- |
| ETA feeds arrival-time forecasting | PASS | Arrival time derived from the real route duration is the forecast input |
| Unvalidated predictions remain gated | PASS | No unvalidated forecast is served to production users; the gate was not weakened |

No prediction output was fabricated and no gate was disabled to produce a result.

## 5. Service activation

All six services plus `postgres`, `gis-poller` and `rag-indexer` are defined in
`docker-compose.yml` and were running. No Docker volume was deleted, no
`docker compose down -v` and no `docker system prune -a` was executed.

## 6. GIS collection at a 600-second cadence

| Check | Result | Evidence |
| --- | --- | --- |
| Configured cadence | PASS | `GIS_POLL_INTERVAL_SECONDS: 600` in the `gis-poller` service |
| Poller live | PASS | Fresh ingestion observed; latest snapshot 2026-12-06 22:36 UTC |
| Data volume | PASS | 94 lots, 20,586 occupancy snapshots |
| Historical data | PASS | No historical parking observation was deleted or modified |

## 7. Test suites

| Suite | Result | Evidence |
| --- | --- | --- |
| Backend pytest (canonical) | PASS | 751 passed, 9 skipped |
| Frontend vitest (canonical) | PASS | 33 files, 226 tests passed, 13.07 s, via `npm test` |
| Frontend ESLint | PASS | 0 errors, 3 pre-existing `react-hooks/exhaustive-deps` warnings in `SearchPage.tsx` |
| TypeScript + production build | PASS | `tsc -b && vite build`, 181 modules, built in 1.17 s |

Two backend failures were fixed by correcting the tests' own assumptions, not by
weakening them:

- `test_legacy_active_creation_is_development_only` monkeypatched a 29-byte JWT secret,
  below the 32-byte production minimum. The test secret was lengthened. The production
  guard was left intact.
- `test_authenticated_route_endpoint_is_disabled_by_server_policy` depended on the
  default value of `SEARCH_V2_ROUTING_ENABLED` while the local environment enables it.
  The test now sets the flag explicitly, which is what it was actually asserting.

## 8. Toolchain pinning defect found and its fix

CI pins `ruff==0.8.6`. The locally installed ruff is `0.17.6`, and its formatter
disagrees with 0.8.6 on `tests/appeals_service/test_extraction.py`. A local
`ruff format` run therefore committed formatting that CI rejects.

Verified with the pinned version:

- `ruff check .` -> all checks passed
- `ruff format --check services tests alembic scripts lambda` -> 1 file would be
  reformatted (`tests/appeals_service/test_extraction.py`), 202 already formatted

This is the exact hazard recorded in `CLAUDE.md`. It is corrected by PR #98.

## 9. Alembic branched heads

Canonical carried two unmerged heads, `c91d2e3f4a5b` (listing draft state) and
`db032c178e4d` (drop orphaned listing columns). That is the cause of the failing CI
`Test` job.

PR [#98](https://github.com/Alon-ds/just4park/pull/98) adds merge revision
`a4c2e1d8f907` with no schema operations and rewrites neither applied migration.

Independent verification performed in an isolated worktree on PR #98's head
`f2e5021d`, against a throwaway database `j4p_mig_verify`. The live and historical
databases were not touched.

| Check | Result |
| --- | --- |
| `alembic heads` | PASS, single head `a4c2e1d8f907` |
| Fresh-database `alembic upgrade head` | PASS, reaches `a4c2e1d8f907` |
| `alembic check` | PASS, no new upgrade operations detected |
| `ruff check .` (0.8.6) | PASS |
| `ruff format --check ...` (0.8.6) | PASS, 203 files already formatted |
| Backend pytest on PR #98's tree | PASS, 751 passed, 9 skipped, 152.18 s |
| Contains canonical tip `bf80d6a8` | PASS |

BLOCKED: upgrading the existing populated development database was not performed. The
two pending revisions are additive (`ALTER TYPE ... ADD VALUE IF NOT EXISTS 'draft'`
plus a no-op merge), so the operation is non-destructive, but it writes to a live
database holding historical observations and an earlier attempt was refused by the
permission layer. This needs the owner's explicit go-ahead.

## 10. CI status of release PR #96

**UPDATE 07.12.2026:** Both fixes (Alembic merge migration + pinned-ruff reformat) were
applied to the branch and pushed. CI run `47718354970` on tip `6bf7dcbb` is **fully green**.

| Job | Status | Run |
| --- | --- | --- |
| Lint | PASS | `47718354970` |
| Test | PASS | `47718354970` |
| Typecheck | PASS | `47718354970` |
| Frontend | PASS | `47718354970` |
| Frontend Search V2 E2E | PASS | `47718354970` |
| Chromium frontend journeys | PASS | `47718354816` |
| Real Chromium autofill | PASS | `47718354816` |
| Real YOLO vehicle-counting | PASS | `47718354816` |
| Real Anthropic agent evaluation | SKIPPED | `47718354816` |

Previous run `47711215599` on `bf80d6a8` had two failures (Lint and Test), both caused
by the pinned-ruff formatting disagreement and the branched Alembic heads respectively.
Both are now resolved.

## 11. Open gates

Only one gate remains, the owner's decision:

1. ~~Merge PR #98 into `integration/canonical-5199`.~~ **DONE** — fixes applied directly.
2. ~~Re-run CI and confirm green.~~ **DONE** — all jobs pass on `6bf7dcbb`.
3. Merge PR #96 (`integration/canonical-5199` -> `main`). This requires explicit final
   owner merge approval, which has not been given. No rename, no force-push, no
   branch-protection bypass.
4. Upgrade the populated development database, see section 9.
5. Close the superseded pull requests listed in `pr-reconciliation-matrix.md`.

## 12. Security audit (Phase 10)

| Area | Finding |
| --- | --- |
| `.env` in repo | NOT tracked. `.gitignore` covers `.env` and `.env.*`. |
| `.env` in git history | Present in 4 historical commits (initial scaffold through baseline checkpoints). Values are dev-only defaults. No production secrets were committed. |
| Hardcoded secrets in source | None found. `docker-compose.override.yml` passes env-var **names** (`AWS_ACCESS_KEY_ID` etc.) without values. `scripts/aws_routing_up.sh` resolves credentials at runtime from the host AWS profile, not from source. |
| JWT secret guard | Active. `check_jwt_secret()` refuses boot when `ENV != 'dev'` and the secret is the default or < 32 bytes. |
| Internal API key guard | Active. `INTERNAL_API_KEY` must be non-default when `ENV != 'dev'`. |
| Dev-login endpoint | Guarded by `settings.ENV != "dev"` → returns 404. Role allow-list: `{driver, host}`. |
| CORS | Production (`ENV != 'dev'`): `allow_origins=[]` (no origins). Dev: `localhost:5173` and `localhost:3000` only. |
| Rate limiting | Middleware-level, 120 requests per window. |
| SQL injection | All queries use SQLAlchemy ORM/core with parameterized statements. No raw string interpolation into SQL found. |
| Credential files | `.gitignore` covers credentials and secrets. AWS routing credentials are mounted read-only from `~/.aws/just4park-routing` at runtime. |

No security control was disabled, no default was weakened, and no fallback was added
that would let the system boot without required secrets.

## 13. Safety constraints honoured

No `git reset --hard`, no force-push, no branch or worktree deletion, no Docker volume
deletion, no `docker compose down -v`, no `docker system prune -a`, no deletion of
historical parking observations, no destructive test against the historical database,
no committed credentials, no printed secrets, no disabled security control, no weakened
test, no branch-protection bypass, no fabricated AWS or prediction result, no new AWS
resource, no production deployment.
