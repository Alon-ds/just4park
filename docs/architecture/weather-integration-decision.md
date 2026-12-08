# Weather Integration — Architectural Decision

**Date:** 2026-12-02  
**Status:** Decided — pending implementation in a future PR

---

## Decision

Weather is **not** a feature of the parking availability prediction model.

Weather is a **lightweight optional context provider** for the Smart Parking Ranking Engine and user experience layer.

---

## Rationale

Adding weather as a prediction feature would:
- Require historical weather data collection and storage
- Introduce a new ML training dependency
- Couple the fail-closed prediction gate to weather API availability
- Complicate the release gate (see `validation.py`)

Weather as a ranking context provider avoids all of this:
- No DB storage, no ML training
- Never blocks parking search
- Degradable: absence of weather data = neutral ranking

---

## Provider

**Open-Meteo** (preferred). Before implementation, verify:
- API availability and uptime SLA
- Licensing for commercial use
- Rate limits

Endpoint: hourly forecast at destination coordinates.  
Fields: `precipitation_probability`, `precipitation`, `temperature_2m`, `apparent_temperature`.

---

## Scope of Effect

| Component | Affected? |
|-----------|-----------|
| `services/prediction_service/` | ❌ No — prediction probability is never modified by weather |
| `services/public_lots_service/` routes | ✅ Ranking weights adjusted during adverse weather |
| Frontend `SearchPage` | ✅ Hebrew UX notifications |
| DB schema | ❌ No — weather is not stored |

---

## Configurable Thresholds (initial product values)

```python
RAIN_PROBABILITY_THRESHOLD = 0.50  # 50 %
HIGH_APPARENT_TEMP_C = 32.0  # °C
EXTREME_APPARENT_TEMP_C = 38.0  # °C
```

These are starting points for product tuning, not safety thresholds.

---

## Hebrew UX Notifications

| Condition | Message trigger |
|-----------|----------------|
| Rain during walk | \u05d2\u05e9\u05dd \u05e6\u05e4\u05d5\u05d9 \u05d1\u05d6\u05de\u05df \u05d4\u05d4\u05dc\u05d9\u05db\u05d4 |
| Heavy rain | \u05d2\u05e9\u05dd \u05db\u05d1\u05d3 \u05e6\u05e4\u05d5\u05d9 |
| High apparent temperature | \u05d7\u05d5\u05dd \u05d2\u05d1\u05d5\u05d4 \u05e6\u05e4\u05d5\u05d9 |
| Extreme heat | \u05d7\u05d5\u05dd \u05e7\u05d9\u05e6\u05d5\u05e0\u05d9 — \u05de\u05d5\u05de\u05dc\u05e5 \u05d7\u05e0\u05d9\u05d4 \u05e7\u05e8\u05d5\u05d1\u05d4 |

---

## Performance Contract

- One forecast request per geographic area (destination coordinates)
- Shared cache TTL: 30 minutes
- Deduplicate concurrent requests
- Short timeouts; non-blocking
- Fetch asynchronously; parking search proceeds even if weather is unavailable

---

## Implementation Plan

**This is NOT part of PR #46.** PR #46 covers prediction infrastructure only.

Weather context belongs in a **separate future PR** alongside the Smart Parking Ranking Engine.

Suggested branch: `claude/weather-ranking-context`  
Prerequisite: Smart Parking Ranking Engine design is finalized.

---

## Testing Requirements (for future PR)

- Rain, extreme heat, normal conditions
- Arrival vs. departure forecast selection
- Cache expiration and concurrent deduplication
- Provider outage (graceful degradation)
- Missing fields in API response
- Timezone handling (Jerusalem local → forecast hour selection)
- Ranking adjustment verified end-to-end
- Prediction availability probability unchanged by weather (regression test)
