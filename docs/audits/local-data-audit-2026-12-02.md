# Just4Park Local Data Audit — 2026-12-02

Read-only audit of the local parking database, live GIS providers, and forecast readiness.
Executed by Claude (Claude Code) on behalf of the Codex prediction team.

---

## 1. Local Environment

| Item | Value |
|---|---|
| Branch | `main` |
| Git status | Clean (only untracked `tmp/`) |
| PostgreSQL | Healthy on `localhost:5433` |
| Alembic revision | `a7c6d3e9f012` (head) |
| Database size | 27 MB |
| Tables | 18 |

### Database Tables

alembic_version, appeal_documents, appeal_drafts, appeals,
availability_windows, bookings, gate_events, listings, lot_stats,
occupancy_snapshots, parking_outcomes, payments, public_lots, quotes,
rag_chunks, routines, trips, users

---

## 2. Historical Occupancy Audit

### Summary

| Metric | Value |
|---|---|
| Total parking facilities (`public_lots`) | 94 |
| Facilities with live occupancy data (snapshots) | 94 |
| Facilities without occupancy data | 0 |
| Total historical observations (`occupancy_snapshots`) | 41,360 |
| All observations source | `live` (GIS provider) |
| Camera observations | 0 (no gate events recorded) |
| Sample/synthetic data | None detected — all source = `live` |

### Temporal Coverage

| Metric | Value |
|---|---|
| Earliest `observed_at` | 2026-11-30 09:43:32 UTC |
| Latest `observed_at` | 2026-12-02 08:12:48 UTC |
| Earliest `fetched_at` | 2026-11-30 09:44:49 UTC |
| Latest `fetched_at` | 2026-12-02 08:12:48 UTC |
| **Independent observation days** | **3** |
| Calendar span | 2026-11-30 to 2026-12-02 |

> **Critical finding**: Only 3 calendar days of real data exist. The configured
> 90-day retention window does not imply 90 days of history. Any forecast
> model trained on this data has minimal temporal coverage.

### Observations Per Day

| Date | Observations |
|---|---|
| 2026-11-30 (Saturday) | 16,544 |
| 2026-12-01 (Sunday) | 22,372 |
| 2026-12-02 (Monday, partial) | 2,444 |

### Status Distribution (Snapshots)

| Status | Count | Percentage |
|---|---|---|
| AVAILABLE | 18,384 | 44.4% |
| UNKNOWN | 17,468 | 42.2% |
| FULL | 2,959 | 7.2% |
| LIMITED | 2,081 | 5.0% |
| CLOSED | 468 | 1.1% |

> **Data quality issue**: 42.2% of observations are UNKNOWN — these are
> excluded from forecast bins per the skill invariants, but they represent
> nearly half of all collected data.

### Current Lot Status (public_lots)

| Status | Count |
|---|---|
| AVAILABLE | 46 |
| UNKNOWN | 39 |
| FULL | 8 |
| CLOSED | 1 |

### Observations Per Lot

All 94 lots have exactly 440 observations each (41,360 / 94 = 440.0).
This is consistent: uniform polling covers all lots each cycle.

Top 5 lots by count (all tied at 440): tlv_88, tlv_173, tlv_2025, tlv_30, tlv_80.

### Duplicates

8,280 duplicate (lot_id, observed_at) pairs detected. This means approximately
20% of snapshot rows share both lot_id and observed_at with another row.
Provider timestamps may repeat when the municipality updates multiple
lots in the same batch.

### Missing Values

| Field | Null count |
|---|---|
| `observed_at` | 0 |
| `status` | 0 |

### Observation Intervals

Average interval between consecutive observations per lot: **~380 seconds (~6.3 minutes)**.

### Hourly Distribution of Snapshots

| Hour (UTC) | Observations |
|---|---|
| 01:00 | 94 |
| 03:00 | 94 |
| 07:00 | 1,782 |
| 08:00 | 3,760 |
| 09:00 | 3,104 |
| 10:00 | 5,448 |
| 11:00 | 3,858 |
| 12:00 | 2,910 |
| 13:00 | 2,916 |
| 14:00 | 2,728 |
| 15:00 | 2,352 |
| 16:00 | 656 |
| 17:00 | 2,820 |
| 18:00 | 2,818 |
| 19:00 | 2,726 |
| 20:00 | 2,728 |
| 21:00 | 1,600 |

> No overnight coverage (22:00-06:00 local) beyond two isolated polls at 01:00 and 03:00.
> Gap at 16:00 suggests a collection interruption.

### Storage

| Table | Size |
|---|---|
| `occupancy_snapshots` | 4,720 kB |
| Entire database | 27 MB |

---

## 3. Live API Verification

Base URL: `https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/`

All 5 layers returned HTTP 200.

### Layer 970 — Public Parking Lots (Live Availability)

| Metric | Value |
|---|---|
| HTTP status | 200 |
| Response time | 1.65s |
| Record count | 94 |
| Spatial reference | WKID 2039 (Israel TM Grid) |
| Has geometry | Yes |
| **Contains live availability** | **Yes** |
| Availability type | Categorical status (`status_chenyon`) |
| Free-space counts | No exact counts |

Key fields: `code_achoza` (lot ID), `shem_chenyon` (name), `ktovet` (address),
`status_chenyon` (status text), `tr_status_chenyon` (provider timestamp, epoch ms),
`UniqueId` (formatted datetime string), `mispar_mekomot_bchenyon` (capacity),
tariff fields, `lat`/`lon`, `x`/`y` (ITM).

> `UniqueId` = `"02/12/2026 10:13:05"` — a provider-side formatted timestamp.
> `tr_status_chenyon` = epoch-millisecond provider timestamp.
> `mispar_mekomot_bchenyon` = 0 in some records (missing capacity data).

### Layer 476 — Traffic Light Zones / Permit Parking

| Metric | Value |
|---|---|
| HTTP status | 200 |
| Response time | 1.54s |
| Record count | 52 |
| **Contains live availability** | **No** |

Fields: `name`, `atar`, `merkazia`, `sug` (type), `num`, street/house fields.
Static permit-parking zone records. No occupancy or status fields.

### Layer 556 — Licensed Parking Lots

| Metric | Value |
|---|---|
| HTTP status | 200 |
| Response time | 1.41s |
| Record count | 249 |
| **Contains live availability** | **No** |

Fields: `address`, `name`, `num_vehicles` (capacity), `num_disabled`,
`lot_area`, `expiry_date`, `license_date`, `covered`.
Static licensing data. `num_vehicles` is a registered capacity, not live count.
`date_import` = `29/01/2025` — over a year old.

### Layer 488 — Ahuzot HaHof Parking Lots

| Metric | Value |
|---|---|
| HTTP status | 200 |
| Response time | 0.68s |
| Record count | 146 |
| **Contains live availability** | **No** |

Fields: `shem`, `ktovet`, `num_vehicles`, `ahuzat_hof_code`, `taarif_yom`,
`sug_chenyon` (type), `rav_chenyon` (multi-lot codes), tariff, contact.
Rich tariff and type data but no live status. Capacity in `num_vehicles` = 193
for first record (much more populated than layer 970 capacity).

> **Integration opportunity**: Layer 488 has real capacity values (`num_vehicles`)
> that could fill the gaps where layer 970 reports `mispar_mekomot_bchenyon = 0`.
> Cross-reference via `ahuzat_hof_code` (488) ↔ `code_achoza` (970).

### Layer 555 — Private Parking Facilities (Arnona Registry)

| Metric | Value |
|---|---|
| HTTP status | 200 |
| Response time | 0.57s |
| Record count | 6,565 |
| **Contains live availability** | **No** |

Fields: street, house number, `t_shimush` (use type), `num_cley_rechev`
(vehicle count/capacity), `shetach_arnona` (area), coordinates.
Municipal property tax registry of private parking. Very large dataset.
Static, no live status.

---

## 4. API Freshness Experiment

Only 1 successful poll completed before a DNS resolution failure interrupted
the experiment. Full 15-minute series was not achieved.

### Single Poll Result

| Metric | Value |
|---|---|
| Request time | 10:13:39 local |
| Records | 94 |
| Provider `UniqueId` | `02/12/2026 10:13:05` |
| Provider `tr_status_chenyon` | Epoch ms (~1796206374xxx) |
| Content hash | `ec63fd1e7dcc` |

> The provider timestamp (`UniqueId`) was 34 seconds before the request time.
> This suggests the GIS server refreshes data approximately every 30-60 seconds,
> but a multi-poll series is needed to confirm actual update frequency vs polling frequency.

**Recommendation**: Retry the freshness experiment when network is stable.
The existing poller runs every ~2 minutes; actual provider freshness may differ.

---

## 5. Forecast Readiness

### Current State

| Metric | Value |
|---|---|
| Lots with forecast bins | 54 / 94 (57%) |
| Lots without forecast bins | 40 (43%) |
| Total forecast bins (`lot_stats`) | 856 |
| Independent observation days | 3 |

### Bin Coverage by Day of Week

| Day of Week | Bins | Lots | Avg Samples | Min | Max |
|---|---|---|---|---|---|
| 0 (Saturday) | 317 | 54 | 5.8 | 5 | 6 |
| 1 (Sunday) | 485 | 54 | 5.3 | 3 | 6 |
| 2 (Monday) | 108 | 54 | 4.0 | 4 | 4 |

> **No coverage for days 3-6** (Tuesday through Friday).
> Friday and Saturday (Israeli weekend) are covered only as day 0 (Saturday).

### Hourly Coverage

Bins exist for hours 9-23. No coverage for hours 0-8.

### Sample Counts Per Bin

| Sample count | Number of bins |
|---|---|
| 3 | 54 |
| 4 | 162 |
| 5 | 108 |
| 6 | 586 |

> Minimum sample count = 3, which is the floor set by the forecast invariant
> ("require at least three samples"). Many bins are at or near this floor.

### Assessment

| Question | Answer |
|---|---|
| Meaningful temporal backtesting possible? | **No** — only 3 days, no train/test split is meaningful |
| Weekday coverage sufficient? | **No** — only Sat/Sun/Mon covered |
| Friday/Saturday (Israeli weekend) coverage? | Saturday only, no Friday |
| Potential temporal data leakage? | Low risk currently (simple hourly averages), but with 3 days any split leaks temporal patterns |
| Current confidence calculation | Simple average of observed statuses per (lot, day_of_week, hour) bin |
| Ranking when forecasts unavailable | 40 lots have no forecast bins; ranking behavior for these lots needs verification |

> **Bottom line**: The forecast pipeline is functional and correctly builds bins
> from real data. However, 3 days of history produces toy-level predictions.
> At least 2-4 weeks of continuous collection are needed before forecasts
> carry meaningful confidence.

---

## 6. Local Verification

### Tests Executed

```
pytest tests/public_lots_service/ -x -q
Result: 11 passed, 1 error in 0.38s
```

The 1 error is `test_forecast_training.py::test_training_requires_three_unique_real_observations`
— it requires a live DB connection that doesn't match the host-side connection
string (expects default port 5432, actual is Docker-mapped 5433). This is a
test configuration issue, not a logic failure.

### Diagnostic Script

`scripts/check_live_lots.py` exists but fails with password authentication error —
it uses the application's default DB URL which doesn't match the Docker-mapped
local setup. The script needs `DATABASE_URL` environment variable or `.env` override.

### Services Health

All 6 services verified healthy (HTTP 200 on `/health`):
ports 8001 (user), 8002 (public-lots), 8003 (marketplace), 8004 (ai),
8005 (appeals), 8006 (cv-edge).

---

## 7. Summary of Findings

### Verified Facts

1. 94 public lots ingested from Tel Aviv GIS layer 970.
2. 41,360 occupancy snapshots collected over 3 calendar days.
3. All snapshots are from live GIS provider (source = `live`), zero camera observations.
4. Zero synthetic/sample data in the database.
5. All 5 GIS layers are accessible and returning data.
6. Only layer 970 contains live parking availability (categorical status, not exact counts).
7. Forecast bins exist for 54/94 lots, covering 3 days of week and hours 9-23.
8. Database migration is at head (`a7c6d3e9f012`).

### Data Quality Issues

1. **42% UNKNOWN status**: Nearly half of all snapshots have UNKNOWN status,
   excluded from forecasts, reducing effective training data.
2. **8,280 duplicate (lot_id, observed_at) pairs**: ~20% of rows are duplicates
   by provider timestamp.
3. **No overnight data**: Hours 0-6 have almost no observations.
4. **Gap at hour 16**: Significantly fewer observations than neighboring hours.
5. **Capacity often 0**: Layer 970 `mispar_mekomot_bchenyon` = 0 for many lots;
   layer 488 has better capacity data that could be cross-referenced.

### Provider Availability

| Layer | Records | Live Availability | Update Frequency |
|---|---|---|---|
| 970 | 94 | Yes (categorical) | ~30-60s (needs confirmation) |
| 476 | 52 | No (static zones) | N/A |
| 556 | 249 | No (static licenses) | N/A |
| 488 | 146 | No (static lots) | N/A |
| 555 | 6,565 | No (static registry) | N/A |

### Historical Coverage

- **3 independent days** (Sat 30 Nov, Sun 1 Dec, Mon 2 Dec partial)
- **No weekday coverage** beyond Monday morning
- **No Friday coverage** at all
- **Daytime only** (roughly 07:00-21:00 UTC)

### Forecast Readiness

- Pipeline functional, produces correct bins from real data
- **Not ready for production predictions** — 3 days is insufficient
- Minimum viable: 2 weeks continuous collection for basic day-of-week patterns
- Recommended: 4+ weeks for reliable hourly patterns across all days

### Recommended Next Steps

1. **Continuous collection**: Ensure the GIS poller runs uninterrupted 24/7 for
   at least 2-4 weeks to build meaningful history.
2. **Overnight polling**: Verify the poller covers hours 22:00-07:00; current
   gaps suggest it may be stopped overnight.
3. **Capacity enrichment**: Cross-reference layer 488 `num_vehicles` with
   layer 970 lots via `ahuzat_hof_code` / `code_achoza` to fill missing capacity.
4. **Duplicate handling**: Investigate the 20% duplicate rate — either deduplicate
   on ingest or accept as multiple polls within the same provider update window.
5. **UNKNOWN status investigation**: Determine why 42% of observations are UNKNOWN
   and whether the provider can be queried more reliably.
6. **Freshness experiment**: Re-run the multi-poll experiment when network is stable
   to measure actual provider update frequency.
7. **Snapshot retention**: Implement the 90-day retention/deletion noted in CLAUDE.md
   watch item #1 before the table grows unbounded.
8. **Test configuration**: Fix `check_live_lots.py` and forecast training test
   to work with the Docker-mapped port (5433).

---

*Audit performed read-only. No data was modified, deleted, or reseeded.*
*No cloud infrastructure was provisioned or changed.*

## Municipal layer metadata refresh, December 4, 2026

One public, read-only metadata request per layer returned an ArcGIS feature layer
with source spatial reference EPSG:2039. This check read schema metadata and
fetched zero feature records. It therefore leaves field completeness, duplicate
rates, actual update intervals, point-in-time reliability, and per-layer reuse
rights open.

| Layer | Published subject | Geometry | Relevant published fields |
| --- | --- | --- | --- |
| [476](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/476?f=pjson) | Netz camera locations | Point | `name`, `atar`, `sug`, `date_import`. Location metadata only. |
| [970](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970?f=pjson) | Ahuzot HaHof lots | Point | `code_achoza`, `status_chenyon`, `tr_status_chenyon` (date), capacity and tariff fields. |
| [556](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/556?f=pjson) | Public lots | Point | `lot_num`, `address`, `num_vehicles`, `num_disabled`, `expiry_date`. |
| [488](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/488?f=pjson) | Overnight resident lots | Point | `ahuzat_hof_code`, `taarif_yom`, `taarif_layla`, `num_vehicles`. |
| [555](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/555?f=pjson) | Private parking locations | Point | Address, use class, floor and `num_cley_rechev`. Rental permission requires separate evidence. |
| [852](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/852?f=pjson) | Roadworks | Polyline | `date_start`, `date_end`, `time_start`, `time_end`, `tzimtzum_netivim`, `avodot_ptuhot`. |
| [853](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/853?f=pjson) | Roadwork points | Point | `date_start_time_start`, `date_end_time_end` (dates), work type and lane reduction. |
| [891](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/891?f=pjson) | Waze reports | Point | `uuid`, `pubMillis`, `updateDate` (date), `type`, `reliability`, `confidence`. |
| [892](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/892?f=pjson) | Waze traffic jams | Polyline | `uuid`, `pubMillis`, `updateDate` (date), `speedKMH`, `length`, `delay`, `level`. |
| [410](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/410?f=pjson) | Digitel events | Point | `NbrId`, `modified`, `publishdate`, `startdate`, `dateImport` (dates), name and location. |
| [745](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/745?f=pjson) | Cultural institutions | Point | `NAME_ENG`, `MAIN_TARBOT`, `OWNER`, `status`, `UniqueId`. |

The municipality publishes general Open Data terms. Before commercial use or
retention, confirm that the catalogue entry for each ArcGIS layer falls under
those terms and check third-party rights separately for the Waze layers. GIS
transport timestamps, publisher updates, event start times, and application
fetch times carry different meanings. [Municipal Open Data terms](https://opendatasource.tel-aviv.gov.il/en/Pages/faq.aspx)
