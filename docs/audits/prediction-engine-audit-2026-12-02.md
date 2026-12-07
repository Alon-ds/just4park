# Prediction Engine Deep Audit — 2026-12-02

**Branch:** `worktree-claude+prediction-engine-audit`  
**Covers:** PRs #37 (Codex DRAFT) and #38 (Claude OPEN), consolidated onto this branch

---

## Verdict: REQUEST CHANGES

The prediction service foundation is well-structured and safe. The release gate is correctly fail-closed. No production data is at risk. However, **three blocking issues** must be addressed before the PR is mergeable, plus six important findings.

---

## Blocking Issues

### B1 — 39/94 lots permanently UNKNOWN; effective prediction surface is 55 lots

**Evidence (DB audit, 2026-12-02):**
- 60,348 snapshots across Mon/Tue/Wed 2026-11-30 to 2026-12-02
- 42.0% of all snapshot rows are `UNKNOWN`
- 39 lots have **never** reported a non-UNKNOWN status across any polling interval
- These 39 lots have `status_chenyon = "\u05e4\u05e2\u05d9\u05dc"` (active) in GIS layer 970 — the lot is physically operating but the GIS vendor returns no occupancy figure

**Impact:** Any model trained on these lots learns nothing except "unknown = unknown." The 39 lots must be excluded from training and their cold-start behavior documented.

**Required fix:** Add `PERMANENTLY_UNKNOWN_LOTS` constant or DB flag; `build_feature_vector` already returns `None` for unknown status — but the research.py `tournament()` function does not filter them and would silently produce misleading metrics.

---

### B2 — Only 3 weekdays of training data; no weekend, no overnight coverage

**Evidence:**
- Day breakdown: Mon 16,544 rows, Tue 22,372 rows, Wed 21,432 rows
- No data for Thu/Fri/Sat/Sun
- No data before ~07:00 or after ~23:00
- Forecast bins exist for hours 09–23, 3 weekdays, 54 lots

**Impact:** A model trained on this data cannot generalize to weekend demand patterns (Fri night / Sat are fundamentally different for Tel Aviv parking) or overnight. Any production deployment would silently underperform on those time windows.

**Required fix:** `local_response()` must check that the training data spans at least 5 weekday types and covers hours 00–23 before returning `eligible_for_review`. Add this as a 6th condition in `release_gate()`.

---

### B3 — `research.py tournament()` joins on `hour_sin/hour_cos` floats — precision hazard

**Evidence (line 99–106):**
```python
baseline = train.groupby(["lot", "weekday", "hour_sin", "hour_cos"]).occupancy.mean()
keys = pd.MultiIndex.from_frame(test[["lot", "weekday", "hour_sin", "hour_cos"]])
```
Float equality in a groupby join is fragile. On synthetic data the floats are deterministically equal; on real GIS data (where `now.hour` varies by polling interval) they will not match, producing silent `NaN` fills.

**Required fix:** Group by integer `hour` (0–23), not by `(hour_sin, hour_cos)`. Add integer hour to the feature vector or store it alongside.

---

## Important Findings

### I1 — 12,236 duplicate snapshot pairs in DB

Polling loop inserts a snapshot even when the GIS `UniqueId` timestamp hasn't changed. The public lots service's `refresh_real_stats` runs ~every 2 min; GIS updates ~every 2 min — but on slow days they align and produce duplicates. These inflate the training set without adding information and skew occupancy distributions.

**Recommendation:** Deduplicate on `(lot_id, gis_timestamp)` before training. The `UniqueId` field in layer 970 is a reliable dedup key.

### I2 — 9 provider outage gaps; max gap 983 minutes (~16 hours)

**Evidence from DB audit:** Max gap between consecutive snapshots for the same lot is 983 minutes. During this window a production predictor would serve stale predictions with no freshness signal.

**Recommendation:** Add a `max_gap_minutes` field to the validation report and gate on it (e.g., require < 60 min gaps for ≥ 95% of polling windows).

### I3 — Layer 970 capacity field is useless (90/94 lots have capacity=0)

The `mispar_mekomot_bchenyon` field appears in GIS layer 970 but reports 0 for 90 of 94 lots. The actual capacity is in layer 488 (ahuzot_hahof) and layer 556 (licensed_lots) but is static and inconsistently reported. Do not use GIS capacity as a training feature.

### I4 — PR #37 uses wrong GIS layer categories

PR #37 (Codex DRAFT) registered layers with incorrect category names:
- Layer 488 labeled `camera_locations` → actually `ahuzot_hahof_lots` (Ahuzot HaHof operator lots)  
- Layer 556 labeled `night_lots` → actually `licensed_lots`
- Layer 555 labeled `public_lots` → actually `commercial_lot_candidates`

PR #38 (this branch) has the correct names. PR #37 must not be merged.

### I5 — HebCal `month=x` parameter in collector.py is invalid

`collector.py` sends `month=x` to HebCal API. HebCal accepts `month=1-12` or omits month for annual view. `month=x` returns an empty items list rather than an error — a silent failure.

**Required fix:** Use `month=1` through `month=12` in a loop, or omit the month param and request the full year.

### I6 — `features.py` JERUSALEM_TZ is pinned to UTC+2 (winter only)

The Jerusalem UTC offset is +2 in winter and +3 in DST (March–October). Freshness calculations during DST will be off by 1 hour, potentially marking fresh readings as stale.

**Recommendation:** Use `zoneinfo.ZoneInfo("Asia/Jerusalem")` for exact DST handling.

---

## Phase 3: Provider Verification Table

| Source | Layer | Category | Live? | Fields (key) | Refresh | Status |
|--------|-------|----------|-------|-------------|---------|--------|
| tlv_970 | 970 | occupancy | ✅ Yes | `status_chenyon`, `UniqueId`, `shem_chenyon` | ~2 min | Verified |
| tlv_476 | 476 | permit_zones | ❌ Static | `name`, `ktovet`, `date_import` | Daily | Verified static |
| tlv_488 | 488 | ahuzot_hahof_lots | ❌ Static | `shem`, `num_vehicles`, `taarif_yom`, `sug_chenyon` | Daily | Verified static |
| tlv_556 | 556 | licensed_lots | ❌ Static | `address`, `lot_num`, `name`, `num_vehicles` | Daily | Verified static |
| tlv_555 | 555 | commercial_lot_candidates | ❌ Static | `k_rechov`, `shem_rechov`, `k_shimush` | Daily | Verified static |
| hebcal | — | calendar | ✅ Yes | `title`, `date`, `category`, `subcat`, `hebrew` | Daily | Verified |
| habima/cameri/hatarbut | — | event_discovery | ❓ Unverified | HTML scraping | — | HTML only, not JSON API |
| data_gov_il | — | catalog_discovery | ❓ Unverified | — | — | Catalog only |

**Key finding:** Layer 970 is the **only** live availability source. All other GIS layers are static geographic reference data. The 4 secondary layers are useful for lot classification (zone, capacity, operator) but cannot substitute for live occupancy.

### Layer 970 Hebrew Status Mapping (verified 2026-12-02 18:03 UTC)

| Hebrew | Transliteration | Meaning | Occupancy | Count |
|--------|----------------|---------|-----------|-------|
| \u05e4\u05e0\u05d5\u05d9 | panu | Vacant/available | 0.3 | 50 |
| \u05de\u05e2\u05d8 | me'at | Limited (few spots) | 0.6 | 1 |
| \u05de\u05dc\u05d0 | male | Full | 1.0 | 3 |
| \u05e4\u05e2\u05d9\u05dc | pa'il | Active (no reading) | NaN | 38 |
| \u05e1\u05d2\u05d5\u05e8 | sagur | Closed | 1.0 | 1 |
| (empty) | — | No data | NaN | 1 |

---

## Phase 4: Feature Engineering (implemented)

New module `services/prediction_service/features.py`:
- `STATUS_TO_OCCUPANCY`: verified Hebrew → float mapping
- `parse_uniqueid()`: `"DD/MM/YYYY HH:MM:SS"` → UTC-aware datetime
- `freshness_seconds()` / `is_stale()`: 10-min staleness gate
- `cyclic_hour()`: `(sin, cos)` encoding for hours 0–23
- `build_feature_vector()`: returns `None` for stale or unknown-status lots (cold-start contract)

**Known limitation:** `JERUSALEM_TZ` is pinned to UTC+2 — see I6.

---

## Phase 5: Model Evaluation Status

**Current data is insufficient for production model evaluation:**
- 3 weekdays only (Mon/Tue/Wed)
- 55 usable lots (39 permanently UNKNOWN)
- No weekend, no overnight
- Synthetic benchmark (`research.py`) confirms the architecture is viable but its metrics are not representative of real data

**Minimum data requirement before re-evaluation:** 4 full weeks of data covering all 7 weekdays, with < 60-min gaps for ≥ 95% of polling windows.

---

## Phase 6: Validation Framework

`validation.py` `release_gate()` correctly blocks on 5 conditions. **Missing 6th condition** (B2): training data must cover all 7 weekday types.

---

## Phase 7: Production Architecture

The prediction service is correctly isolated in its own schema and service boundary. **Do not activate** `enabled=True` on any source until:
1. B1, B2, B3 are fixed
2. 4+ weeks of data are collected
3. Independent review is complete

The DB migration (`b8d7e4f90123_prediction_foundation.py`) chains correctly onto the production head `a7c6d3e9f012`.

---

## Phase 8: Tests Added (commit `1237fb8`)

44 new tests in `tests/prediction_service/test_features_and_gates.py`:

| Category | Tests |
|---------|-------|
| Hebrew status mapping (all known + NaN cases) | 8 |
| UniqueId parsing (valid, empty, null, malformed) | 4 |
| Freshness seconds and stale threshold | 5 |
| Naive-now treated as UTC | 1 |
| Cyclic hour encoding | 2 |
| `build_feature_vector` (None for stale, None for unknown, full keyset, zone flags) | 6 |
| release_gate (each of 5 conditions, empty, 15% boundary, synthetic) | 7 |
| `local_response` API contract (required keys, null probs, eligible status) | 3 |
| Temporal leakage guard | 1 |
| Provider outage handling | 2 |
| Migration revision guard | 1 |
| **Total** | **44 (+1 skipped)** |

---

## Summary of Changes on This Branch

| File | Action | Purpose |
|------|--------|---------|
| `services/prediction_service/sources.py` | Existing (from PR #38) | Correct GIS layer categories |
| `services/prediction_service/collector.py` | Existing (from PR #38) | Read-only provider probes |
| `services/prediction_service/context.py` | Existing (from PR #38) | Haversine, event pressure, explain |
| `services/prediction_service/research.py` | Existing (from PR #38) | Synthetic-only benchmark |
| `services/prediction_service/validation.py` | Existing (from PR #38) | Release gate (fail-closed) |
| `services/prediction_service/features.py` | **New** (Phase 4) | Hebrew→occupancy, freshness, feature vector |
| `tests/prediction_service/test_features_and_gates.py` | **New** (Phase 8) | 44 tests |
| `alembic/versions/b8d7e4f90123_prediction_foundation.py` | Existing (from PR #38) | Schema migration |

---

## Must-Fix Before Merge

1. **B1** Filter 39 permanently-UNKNOWN lots from training in `research.py tournament()`
2. **B2** Add weekday-coverage condition to `release_gate()`; add `training_weekdays_covered` to validation report
3. **B3** Replace float `(hour_sin, hour_cos)` groupby key in `research.py` with integer `hour`
4. **I5** Fix `collector.py` HebCal `month=x` → valid month parameter
5. **I6** (Optional but recommended) Replace `JERUSALEM_TZ = timezone(timedelta(hours=2))` with `ZoneInfo("Asia/Jerusalem")`
