# Arrival forecast integration handoff — 2026-12-06

Owner: independent CTO coordination. Engineering owners: Codex (backend, data and model), Claude (frontend and browser integration). Read AGENTS.md and applicable project skills first. Issue #59 is the coordination ledger. This branch is a handoff, not a release branch. Do not merge it into main or replace an active worktree.

## Start here

```bash
git fetch origin cto/arrival-forecast-handoff
git show origin/cto/arrival-forecast-handoff:docs/engineering/arrival-forecast-handoff/README.md
```

The companion patches.json contains exact copies of the three previously tested Git patches, compressed and encoded to preserve their bytes (including historical removed localized source lines). Read each patch before applying. Extract outside the checkout using Python standard library:

```bash
handoff_dir="$(mktemp -d)"
git show origin/cto/arrival-forecast-handoff:docs/engineering/arrival-forecast-handoff/patches.json > "$handoff_dir/patches.json"
python3 - "$handoff_dir" <<'PY'
import base64, gzip, hashlib, json, pathlib, sys
directory = pathlib.Path(sys.argv[1])
for name, item in json.loads((directory / "patches.json").read_text()).items():
    assert pathlib.Path(name).name == name and name.endswith(".patch")
    data = gzip.decompress(base64.b64decode(item["gzip_base64"], validate=True))
    assert len(data) == item["size"]
    assert hashlib.sha256(data).hexdigest() == item["sha256"]
    path = directory / name
    path.write_bytes(data)
    print(path)
PY
```

Before any application inspect git status, compare the current code and use git apply --check. If a check fails, reconcile the intent and preserve newer equivalent changes. Never force apply. Do not cherry-pick this handoff branch wholesale: it contains coordination material only.

## Patch ownership and evidence

| Patch | Owner | Reviewed source | Independent limited verification |
|---|---|---|---|
| just4park_dev_proxy_fix.patch | Claude | PR #81 a4b1a75e295321a6feb38bcd0bc9ba6de25b1b49; vite.config.ts blob e697f22cda93c05a4d2db70f9d7bb9776632ec95 | 12 TypeScript/Node assertions, compiled isolated helper |
| just4park_prediction_integrity_fix.patch | Codex | PR #62 8a864853cfa8f1c1eb7efbd951a06f22057ce3c3; tournament.py blob 0706540c72e4956007b9ed2ac377ec04356df990 | 19 focused tests, six-model synthetic smoke; isolated exact-source evaluation functions |
| just4park_forecast_readiness_fix.patch | Codex | PR #62 same SHA; validation.py blob 8eb89f30484465dd22866ae16439e6890c8e8576 | 18 focused tests, 10,000 differential gate comparisons unchanged |

These are targeted local experiments, not full repository verification or production approval. Full project lint, types, unit/integration tests and independent review are required after application. Do not mark task rows VERIFIED until exact-head evidence exists. No current app DB, external paid API or live device was used. Earlier GPS and runner patches are not included because Claude has subsequently implemented overlapping changes; use the latest review instead.

## Current verified repository boundaries

- Canonical search reference PR #72 dbfe5f0914c99f04e365c8d364efa6edeeb2c2ab exposes POST /v1/lots/search/v2 with candidate arrival fields and categorical availability. No calibrated arrival probability is present in the reviewed response schema. Forecast/sample evidence is deliberately suppressed in production ranking.
- Claude PR #81 a4b1a75e has existing lotsApi.searchV2 and RecommendedLotCard. The audited Vite proxy targets ports 8001-8006. Codex reported a separate local demo on 5200 with users/lots/marketplace at 8201-8203; actual local overrides remain unverified by the CTO.
- Codex reported candidate-arrival fixes and 744 backend passes / 10 skips on a dirty local recovery merge. The recovery ref was not remotely available at the checkpoint. Preserve those changes, obtain exact commit and review before integration.
- Existing research horizons: 15, 30, 60, 120 minutes. Reported 2026-12-06 data: 105844 raw, 25344 unique, 94 lots, 7 UTC dates, 57.3% occupied lot-hour slots. These are historical reported audit metrics, not current or training-only coverage. The 28 training-day and 70% coverage requirements have not been demonstrated. Four chronological partitions with 50% training may require roughly 56+ days of history; actual evidence governs. Do not relax the release gate to meet a deadline.

## Shared API contract proposal (agree before implementation)

Keep existing compatible response fields. Add optional current_occupancy and arrival_forecast objects to each public-lot recommendation. Define explicit server-side modes: disabled, synthetic_demo, shadow, validated_real. Synthetic demo must be isolated and visibly labeled. Shadow predictions remain internal, never served as validated results or used in ordinary user-facing ranking.

Current occupancy: tier, observed_at, fetched_at, freshness_minutes, source, is_stale. This is not a forecast.

Arrival forecast: status (unavailable, demo, validated), probability_available (0..1 or null), issued_at, target_arrival_at, horizon_minutes, model_horizon_minutes, model_version, source, limitations, unavailable_reason. Time values are timezone-aware ISO 8601. Compute horizon from issue time to target parking arrival; do not substitute driving duration for future departures. A missing arrival, unsupported horizon, stale inputs or unvalidated model returns null probability. No silent interpolation, clamping, rounding to a different horizon or extrapolation. Do not equate ranking score, confidence or categorical occupancy with probability. Validate 0 and 1 as valid probabilities; reject NaN and out-of-range values. Model release decisions derive from a trusted independently reviewed report, never client-supplied booleans. Preserve actual price and provenance statuses; unknown price is not free.

Illustrative synthetic response fields only, not observed real data:

```json
{
  "lot_id": "demo-lot-b",
  "parking_arrival_at": "2026-12-06T16:00:00Z",
  "current_occupancy": {"tier": "FULL", "source": "sample", "observed_at": "2026-12-06T14:00:00Z", "fetched_at": "2026-12-06T14:00:00Z", "freshness_minutes": 0, "is_stale": false},
  "arrival_forecast": {"status": "demo", "probability_available": 0.88, "issued_at": "2026-12-06T14:00:00Z", "target_arrival_at": "2026-12-06T16:00:00Z", "horizon_minutes": 120, "model_horizon_minutes": 120, "model_version": "synthetic-demo-v1", "source": "synthetic_demo", "limitations": ["Synthetic example only"], "unavailable_reason": null}
}
```

## Codex execution

1. Reconcile actual recovery worktree and push reviewed exact changes for independent review; do not merge main. Read live-data skill.
2. Inspect and apply the prediction integrity and readiness patches only where not superseded. Test all consumers of split_by_time with target_fetched_at. Investigate retrospective conflict quarantine, authenticated dataset provenance, expected-slot coverage, horizon-specific data and legacy forecast paths.
3. Implement a batched forecast interface after route resolution and individual candidate arrival calculation in Search V2. Keep current observation separate. Serve null for unsupported/unvalidated estimates. Keep forecast flags fail-closed.
4. Implement deterministic isolated demo providers for addresses, routes, occupancy and forecast; preserve real orchestration and DB. Implement readiness diagnostics per horizon. Do not enable paid live provider calls without authorization.
5. Implement append-only shadow prediction ledger (lot, issue time, target, horizon, model version, feature snapshot provenance, predicted probability, outcome observation and fetch time, matching tolerance). Deduplicate issue keys. Evaluate future outcomes without forward-filling or using unknown/closed as negative labels. Validate variable-horizon forecasts independently rather than silently interpolating.
6. Compare persistence/seasonal/Markov and ML models by chronological holdout Brier, log loss, PR-AUC, calibration, false availability, abstention and coverage per lot/horizon. Purge by both target observation and target availability timestamps. No synthetic training rows mixed into real validation. Run ablations for weather/events and other point-in-time covariates.
7. Publish exact contract, representative actual demo API responses and tests in Issue #59. Use only isolated disposable PostgreSQL for destructive test fixtures.

## Claude execution

1. Inspect dev proxy patch and current local demo before changing ports. If equivalent config exists, use it. Set JUST4PARK_DEV_API_PORT_OFFSET=200 only for isolated demo services. Default 0 preserves normal ports. Verify user/lots/marketplace health, auth and API payloads from browser. From frontend directory, with port free: JUST4PARK_DEV_API_PORT_OFFSET=200 npm run dev -- --port 5200 --strictPort.
2. Coordinate additive TS types and cards with Codex. Do not implement an independent frontend model. Display current occupancy separately from future availability, show arrival time, forecast status and limitations. Render probability only in explicitly labeled demo or validated mode. Display unknown for missing forecasts. Preserve RTL, white background, verified price handling and accessibility.
3. Complete existing review findings and Sprint 8/9. Recalculate search when ETA inputs change, reject stale results and ensure manual arrival semantics are explicit.
4. Verify browser server/worktree identity, correct strict port, isolated authentication, actual Chromium and WebKit. Do not count mocked/visual tests as real backend or real-device verification. Record skips with reasons.

## Shared acceptance

Use actual frontend, backend and disposable PostgreSQL. Demo external dependencies are deterministic and clearly labeled. Use a scenario with one 120-minute parking arrival and other distinct candidate arrival times. Assert that every forecast request uses its own candidate timestamp, not destination ETA or departure. Confirm real Search V2 request/response in browser network trace, price/ranking behavior and map cards. Then disable forecast and verify unknown is rendered. Verify unsupported 130-minute horizon, future departure, provider failure, stale GPS/ETA/search response, budget and fixed exit. Separate live-provider and physical-device acceptance; no unauthorized paid calls.

Required output: exact tested SHA, full gates, screenshot and network evidence, model/data readiness, independent review and remaining blockers in Issue #59. No deployment, force push, main merge, destructive migrations, fake real predictions or weakened gates.

Reference checkpoints:
- https://github.com/Alon-ds/just4park/issues/59#issuecomment-7449602761
- https://github.com/Alon-ds/just4park/issues/59#issuecomment-7449691192
- https://github.com/Alon-ds/just4park/issues/59#issuecomment-7448924342
- https://github.com/Alon-ds/just4park/pull/81#issuecomment-7449170610
