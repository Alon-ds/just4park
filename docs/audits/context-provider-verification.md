# Context Provider Verification

**Date:** 2026-12-07

## GIS Layers

| Layer | Category | Purpose | Live Occupancy? | Verified | Ingestion Status |
|-------|----------|---------|-----------------|----------|-----------------|
| 970 | occupancy | Real-time parking status | **Yes** | Active, 28,955 records | Polling every 120s |
| 556 | licensed_lots | Licensed parking lot registry | No | Static reference | Daily check |
| 555 | commercial_lot_candidates | Commercial lot candidates | No | Static reference | Daily check |
| 488 | ahuzot_hahof_lots | Ahuzot HaHof operator lots | No | Static reference | Daily check |
| 476 | permit_zones | Residential permit zones | No | Static reference | Daily check |
| 410 | events | Municipal events | No | **Not yet ingested** | Registered, disabled |
| 745 | venues | Entertainment venues | No | **Not yet ingested** | Registered, disabled |
| 579 | beaches | Beach facilities | No | Static reference | Weekly check |
| 479 | roadworks | Road closures | No | **Not yet ingested** | Registered, 15min interval planned |
| 636 | traffic_directions | Traffic direction data | No | Static reference | Daily check |
| 925 | businesses | Business registry | No | Static reference | Weekly check |

## External Sources

| Source | Category | URL | Status | Notes |
|--------|----------|-----|--------|-------|
| hebcal | Calendar | hebcal.com/hebcal | Registered, disabled | Israeli holidays, Shabbat |
| habima | Events | habima.co.il | Registered, disabled | Theater schedule |
| cameri | Events | cameri.co.il | Registered, disabled | Theater schedule |
| hatarbut | Events | hatarbut.co.il | Registered, disabled | Concert hall schedule |
| data_gov_il | Catalog | data.gov.il | Registered, disabled | Government open data |

## Weather

No weather provider is currently registered or integrated. Options:
- Israel Meteorological Service (IMS): Official, free API for research use
- OpenWeatherMap: Commercial API with free tier
- Visual Crossing: Historical + forecast API

**Recommendation:** Defer weather integration to a separate PR after sufficient
historical parking data exists. Weather features cannot be validated with only
5 days of parking observations.

## Current Model Integration Status

| Feature Category | Registered | Data Collected | Feature Engineered | In Model |
|-----------------|-----------|----------------|-------------------|----------|
| Time (hour, weekday) | Yes | Yes | Yes | Yes (baseline) |
| Parking lot identity | Yes | Yes | Yes | Yes (baseline) |
| Weather | No | No | No | No |
| Calendar (holidays) | Registered | No collection | No | No |
| Events | Registered | No collection | No | No |
| Road closures | Registered | No collection | No | No |
| Event pressure | Code exists | No data | Yes (context.py) | No |

## Action Items

1. **Priority:** Continue accumulating parking occupancy data (layer 970)
2. **Next:** Enable hebcal calendar source for holiday detection
3. **Then:** Enable events (layer 410) and roadworks (layer 479) collection
4. **Later:** Weather provider selection and integration
5. **Deferred:** Venue scraping (habima, cameri, hatarbut) — requires parsing HTML
