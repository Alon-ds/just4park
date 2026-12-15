# JUST4PARK Prediction V3 — Checkpoint 02

**Date:** 2026-12-09 (Asia/Jerusalem)
**Checkout:** `/Users/alon/just4park`  
**Branch:** `devloper`  
**HEAD at this report revision:** `ed403fec56c7da5f7c9af2b7468881d055ee50a6`
**Scope:** read-only recovery investigation, active-checkout database setup, live event-source checks, event activation logic and tests.

## Critical database incident

The local `.env` `DATABASE_URL` resolves to `localhost:5433/just4park`. At the time of the Alembic command, port 5433 belonged to container `just4park-recovered-postgres-1`, Compose project `just4park-recovered`, historical working directory `/Users/alon/Desktop/just4park-canonical-5199`, and volume `just4park-recovered_pgdata`.

I mistakenly ran `uv run alembic upgrade head` before confirming that effective URL against the active checkout database. Alembic reported and applied these three schema upgrades to the historical database: `a4c2e1d8f907 -> 7e3a9c5d1b2f -> a8f1d3c6e902 -> b7c9d1e4f602`. A later read-only query confirmed the historical database is at `b7c9d1e4f602`, has 38,170 `occupancy_snapshots`, and contains the prediction tables. No attempt was made to reverse the migration; that would be another write to the protected historical database. No occupancy row imports or edits were performed.

The container itself reports `RestartCount=0`, but logs show repeated PostgreSQL postmaster recovery/reinitialization episodes: server children exited (including exit code 2), recalcitrant children were SIGKILLed, data-directory fsync took minutes, then WAL redo/checkpoint completed and the server became ready. The current SQL state is `pg_is_in_recovery=false`; PostgreSQL is 16.16. No WAL-corruption or file-permission error was found in the inspected log excerpts. Disk availability was 29 GiB (86% used); macOS memory pressure reported 33% free. These facts do not establish the crash trigger. It is not confirmed whether resource pressure, a process signal or another condition caused the child exits.

## Database setup

The active checkout container is `just4park-postgres-1`, project `just4park`, volume `just4park_pgdata`, PostgreSQL 16.16. Its host mapping is `127.0.0.1:5433 -> 5432`; the recovered container remains stopped, so this port reaches only the active checkout. The checkout's Alembic graph has one head, `b7c9d1e4f602`; active `just4park` is at that head with 26 application tables and `btree_gist`, `plpgsql`, and `vector`. PostgreSQL reports ready, healthy, and `pg_is_in_recovery=false`. The migration was applied to the active checkout database; migration persistence across a separate restart was not tested.

A separate `just4park_test` database is owned by non-superuser `j4p_test_runner`, with `vector` and `btree_gist` installed. Tests verified the connected database, user and non-recovery state. Adding `btree_gist` resolved the fixture setup error for the `bookings` GiST exclusion constraints. The active root DB and disposable test DB share the checkout's PostgreSQL container and persistent `just4park_pgdata` volume but have separate database identities. No test fixture connected to historical data.

## Historical dataset reconciliation

Prior read-only file inventory (see [PRED-002 inventory](prediction-data-inventory-2026-12-08.md)) found:

| Dataset | Raw rows | Prior distinct key `(lot_id, observed_at, source, status)` | Notes |
|---|---:|---:|---|
| Dec 8 custom dump | 37,794 | 35,862 | 1,932 repeats; 145 lot IDs; 2026-11-30 through 2026-12-08 |
| Historical gzip CSV | 90,334 | 21,426 | 68,908 repeats; 94 lot IDs; through 2026-12-03 |
| Dec 6 SQL dump A | 20,304 | 19,476 | 828 repeats; exact row-for-row duplicate of dump B |
| Dec 6 SQL dump B | 20,304 | 19,476 | Same rows as A; do not add A and B |
| CSV plus Dec 8 dump | — | 37,812 | Prior union under the status-inclusive key; CSV adds 1,950 identities |
| Historical database, read-only check | 38,170 | not recomputed | Current table count after the accidental schema migration; this is not a file reconciliation |

### Reconciliation using the provider timestamp semantics

The live Tel Aviv GIS layer 970 definition returned HTTP 200. It identifies `code_achoza` as the lot code, `tr_status_chenyon` as a date field aliased “תאריך סטטוס חניון” (parking status date), `status_chenyon` as parking status, and `UniqueId` separately as a system ID. The checked-in GIS client maps `tr_status_chenyon` to `observed_at`. This supports using `(lot_id, observed_at, source)` as the observation identity; status is a value/version attribute, not part of the identity. The stored exports still omit the provider `UniqueId` and raw provider payload, so provider revision lineage cannot be reconstructed.

I parsed the occupancy rows in all four local files again. “Exact duplicate” below means identical stored record content, including `fetched_at` but ignoring the database surrogate `id`. A content version is `(logical identity, status, confidence, free_spots)`; `fetched_at` is the retrieval time, not a source revision ID. “Same-content refetches” are additional rows for the same logical identity with unchanged content.

| Dataset | Raw rows | Exact duplicate records | Logical observations | Distinct content versions | Same-content refetch rows | Status conflicts | Missing observed/fetched | Lots | Jerusalem local observation dates / weekdays |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Dec 8 custom dump | 37,794 | 0 | 35,862 | 35,862 | 1,932 | 0 | 0 / 0 | 145 | Nov 30–Dec 3, Dec 7–8; Mon–Thu |
| Historical CSV | 90,334 | 0 | 21,426 | 21,426 | 68,908 | 0 | 0 / 0 | 94 | Nov 30–Dec 3; Mon–Thu |
| SQL dump A | 20,304 | 0 | 19,476 | 19,476 | 828 | 0 | 0 / 0 | 94 | Nov 30–Dec 3; Mon–Thu |
| SQL dump B | 20,304 | 0 | 19,476 | 19,476 | 828 | 0 | 0 / 0 | 94 | Nov 30–Dec 3; Mon–Thu |

Observed-time ranges (UTC): Dec 8 custom dump `2026-11-30 09:43:32.637`–`2026-12-08 07:25:45.195977`; CSV and both SQL dumps `2026-11-30 09:43:32.637`–`2026-12-03 13:39:29.992094`. The two SQL files have matching ranges. Fetch-time ranges are recorded in the linked inventory report.

Every row had `observed_at <= fetched_at`. The zero-conflict counts cover both multiple statuses per logical observation and conflicting statuses at the same fetch time. No late correction was observed: all repeated rows of an identity had the same status, confidence and free-spots payload. Since provider revision IDs are absent, this is an export-level result, not proof that the provider never revised an observation. The prior status-inclusive counts remain numerically equal because no status conflicts were found.

The date list above uses Asia/Jerusalem. The Dec 8 dump has seven UTC dates (`2026-11-30`–`2026-12-03`, `2026-12-06`–`2026-12-08`), but only six local dates: UTC observations from Dec 6 fall on Dec 7 in Israel. This reconciles the earlier “seven dates” note with the local weekday/date coverage.

| Pair | Shared logical observations | Union |
|---|---:|---:|
| Dec 8 dump ∩ CSV | 19,476 | 37,812 |
| Dec 8 dump ∩ SQL A | 19,476 | 35,862 |
| CSV ∩ SQL A | 19,476 | 21,426 |
| SQL A ∩ SQL B | 19,476 | 19,476 |

The SQL A/B files are duplicate snapshots of the same observation dataset and each is an exact subset of the CSV and Dec 8 dump. Therefore the row counts are not additive. The union of all files is 37,812 logical observations. Source row IDs remain dataset-scoped and were not used for overlap.

### Leakage-safe training eligibility

The CSV is the only export with a `source_type` column and its manifest declares all rows `real_gis`; the existing tournament provenance gate therefore returns `real` for this CSV. That declaration is not independent raw-provider proof. It contains 21,426 logical observations: 9,348 `AVAILABLE`, 716 `LIMITED`, 1,213 `FULL`, 9,927 `UNKNOWN`, and 222 `CLOSED`. Under the checked-in tournament label map (`AVAILABLE`/`LIMITED` = 1, `FULL` = 0; `UNKNOWN`/`CLOSED` excluded), **11,277 unique labeled observations** are eligible as source examples after timestamp and conflict checks. The CSV has 90,334 fetch rows, 90,334 rows with `fetched_at`, and no observed-after-fetched rows.

I also ran the existing AS-OF issue/target matching logic with 10-minute issue stride on the declared-real CSV. Its result is not the same as the number of labeled source observations:

| Forecast horizon | Matched AS-OF examples | Chronological train examples | Validation | Calibration | Holdout | Lots with train examples |
|---:|---:|---:|---:|---:|---:|---:|
| 15 min | 108 | 54 | 0 | 0 | 54 | 54 |
| 30 min | 4,348 | 1,493 | 216 | 1,350 | 702 | 54 |
| 60 min | 3,406 | 1,092 | 108 | 1,134 | 540 | 54 |
| 120 min | 2,794 | 695 | 0 | 864 | 563 | 54 |

There are 11,394 candidate 10-minute issue slots over the 94 source lots; 11,014 had a known current label within the engine’s 600-second freshness rule. Forty lots had no valid current state and were skipped because `_lot_examples()` returns an empty frame that `build_examples()` cannot concatenate safely for such a lot. Validation is empty at 15 and 120 minutes. The data spans four local weekdays over four days, has no weekend coverage, and does not meet the 28-day/seven-weekday release gate. Thus 11,277 is the exact count of unique labeled CSV observations eligible as source records; the per-horizon training-example counts above are the actual chronological fit counts under the current AS-OF protocol. Neither supports release or a complete 48-hour forecast. The later 35,862 observations in the Dec 8 dump have no `source_type` provenance column and remain excluded by the fail-closed provenance gate until their lineage is verified.

The declared-real CSV was copied into a protected local staging dataset at `/Users/alon/.just4park-backups/prediction-v3-checkpoint-02-staging/eligible_source_rows.csv` (90,334 rows, mode 0600; containing directory mode 0700). Batch `prediction-v3-checkpoint-02-csv-20261209`; staged file SHA-256 `1d5fa010ad11064b83a8a70f56714fa01c873cc31457d216ceb940cc619fe278`; manifest SHA-256 `7e2d85647bb4f5ca40abde21938bbb2a15f0becafc7a9b6bd6e46a15f7fa5e01`. The manifest records source checksums, counts, exclusions, time range, provenance caveat and eligibility. Staging preserves every CSV fetch row and namespaces original IDs by source dataset; no provider revision ID was fabricated. The three other original exports remain unchanged and were excluded from candidate training staging because they lack `source_type`. Nothing was imported into either active or historical observation tables, and no cross-dataset lot mapping was assumed. Source locations and checksums are listed in the [PRED-002 inventory](prediction-data-inventory-2026-12-08.md).

## GIS poller

The checked-in Compose file previously set `GIS_POLL_INTERVAL_SECONDS=600`, while the poller default and prediction source metadata still described 120 seconds. At inspection, the active Compose project had only PostgreSQL running; the poller was not running. There is no verified successful ingestion cycle, source freshness, PostgreSQL write, deduplication or retry evidence from this checkpoint. Polling was not started.

## Verified source registry and real events

Live requests were made to the municipal ArcGIS REST service at `https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer`. Layer queries returned HTTP 200; `outSR=4326` was requested to obtain WGS84 coordinates. The table gives the exact query endpoint for each retrieved GIS layer and the official calendar page for verified venues.

| Source | Retrieval and observed fields | Date/time, geometry and limitations |
|---|---|---|
| Municipal GIS layer 410, DigiTel events | Official endpoint: [`/MapServer/410/query`](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/410/query?where=1%3D1&outFields=%2A&returnGeometry=true&outSR=4326&f=json). Public ArcGIS Feature Layer; HTTP 200 and sample records; title, summary, location, `startdate`, `dateImport`; point geometry. | Start date and point location available; no end time, attendance or capacity field. Current published/active listings only were inspected; historical archive and refresh cadence are not documented in layer metadata. |
| Municipal GIS layer 852, road works/events | Official endpoint: [`/MapServer/852/query`](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/852/query?where=1%3D1&outFields=%2A&returnGeometry=true&outSR=4326&f=json). Public ArcGIS Feature Layer; HTTP 200, 194 records; fields include `date_start`, `time_start`, `date_end`, `time_end`, `tzimtzum_netivim`, `sivug_yom_layla`, `commnets`, and `date_import`; polyline geometry. | Start/end times and route geometry available. Lane reduction/closure can be null or free text. One future Hanukkah fair record included the free-text note `צפי קהל 50000`; this is not a typed attendance field. The response showed `date_import` 2026-12-08 18:44:16; update interval is unspecified. |
| Municipal GIS layer 853, point road works/events | Official endpoint: [`/MapServer/853/query`](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/853/query?where=1%3D1&outFields=%2A&returnGeometry=true&outSR=4326&f=json). Public ArcGIS Feature Layer; HTTP 200 and sample records; epoch start/end fields, closure fields, import date and point geometry. | Start/end and point location available. Attendance is not a typed field. Current feature response only; historical cadence/retention unspecified. |
| Habima official schedule | Official endpoint: [presentations calendar](https://www.habima.co.il/presentations/) (HTTP 200). December calendar lists Dec 9: `הנערה מהדואר` 20:00 and `יתוש בראש` 20:30; Dec 10: backstage tour 17:30, `הנערה מהדואר` 20:00, `יתוש בראש` 20:30 and `שלופתא` 21:30. | Future schedule and start times available; schedule page supplies no coordinates, end times, attendance or venue capacity. No machine API or refresh interval verified. |
| Cameri official schedule | Official endpoint: [performances calendar](https://www.cameri.co.il/%D7%9C%D7%95%D7%97-%D7%94%D7%95%D7%A4%D7%A2%D7%95%D7%AA/) (HTTP 200). Dec 9: `פיטר פן` 10:00, 13:00, 16:30; `הציפור הכחולה` 10:30, 16:30. Dec 10: `הציפור הכחולה` 10:30, 13:30, 16:30; `אגממנון` 20:00. | Future schedule and start times available; location is venue-level only. No end times, attendance or capacity in the calendar. |
| Charles Bronfman Auditorium | Official venue calendar page was discovered, but an exact Dec 9–10 event record was not verified in this checkpoint. | Retrieval/API freshness, end times and attendance remain unverified. |
| Israeli Opera | Official endpoint: [performance calendar](https://www.israel-opera.co.il/show/). The official December 2026 calendar lists `סביב העולם ב־80 יום` on Dec 9 at 17:00 and Dec 10 at 10:00. | Date/time and venue address are available; no end time, attendance or capacity was surfaced in the calendar. The page does not document update cadence or a machine API. |
| Menora Mivtachim Arena | No official Dec 9–10 event schedule record was retrieved. | Unverified. |
| Bloomfield Stadium | Club schedule search result showed a Maccabi Tel Aviv home fixture on Dec 12, outside the requested dates. No Dec 9–10 event was verified. | Not used as a Dec 9–10 event. Venue endpoint and attendance/capacity remain unverified. |
| Expo Tel Aviv | Official endpoint: [events and exhibitions](https://expotelaviv.co.il/allevents/). Its listing includes `טופ סיקרט פסטיגל` on Nov 30–Dec 16, 2026, overlapping both requested dates; it also lists EMMA Israel on Dec 12, outside the dates. | Multi-day date span verified, but no Dec 9/10 daily schedule, start/end time, attendance or capacity. API and update cadence not documented. |
| Municipal road closures | The official “Closed Roads” page returned HTTP 472 Access Denied. GIS 852/853 remained accessible and supplied actual work/event geometry. | Do not treat the inaccessible page as evidence that no closures exist. |
| Israeli holiday calendar, marathon, night run, other festivals | Not verified against an authoritative event/calendar feed in this checkpoint. | No unsupported event records were added. |

The public ArcGIS query endpoints required no credentials. The inspected layer metadata did not establish a redistribution license or guaranteed refresh interval; check terms before redistribution or relying on a freshness SLA. The two venue calendars are public webpages rather than verified APIs.

### Demonstration on live event and parking data

A live layer 852 record identified a Hanukkah fair at Kikar HaTarbut (Habima), Dec 10–13, 2026, 16:00–23:00, with two line-geometry vertices and the comment `צפי קהל 50000`. A live layer 970 query returned 94 parking lots. Lot 42 (`התרבות`) was nearest: 41.04 m from the event point and 37.53 m from the verified route geometry. At Dec 10, 14:30 Asia/Jerusalem, the event activation helper returned `1.0`, a 2,000 m radius and `attendance_uncertain=False`. Attendance was manually read from free text; it is not a normalized provider field. This is an experimental feature demonstration, not an adjusted parking probability.

## Event activation implementation

`services/prediction_service/context.py` now exposes an `EventActivation` result and `event_activation()` helper. It implements the approved inclusive 1 km/2 km spatial radii, unknown-attendance uncertainty, start minus 90 minutes, end plus 60 minutes, start-inclusive/end-exclusive timing, cancellation, point/route distance, timezone validation, point-in-time `known_at`, and unknown output when coverage or event end is unknown. Each event is evaluated independently; overlapping events remain separate. The output is a feature only and is not converted into a parking probability adjustment. Route distance uses a local tangent-plane approximation over verified WGS84 geometry.

Focused tests cover 8,000 and 8,001 attendance, exact/outside radii, temporal boundaries, overlaps, unknown attendance, cancellation, missing end, midnight/time zones, route geometry, future-known events and unverified coverage.

- First TDD run failed at collection because `event_activation` did not exist, as expected.
- Final focused run before the latest owner-local edits: `uv run pytest -q tests/prediction_service/test_event_activation.py tests/prediction_service/test_features_and_gates.py tests/prediction_service/test_research_foundation.py` — **96 passed**.
- `uv run ruff check services/prediction_service/context.py tests/prediction_service/test_event_activation.py` — passed.
- Exact combined target set, against `just4park_test` at HEAD `ed403fec56c7da5f7c9af2b7468881d055ee50a6`: `uv run pytest -q --tb=short tests/prediction_service tests/public_lots_service/test_forecast_training.py tests/public_lots_service/test_context_forecast.py tests/public_lots_service/test_occupancy_provider.py tests/public_lots_service/test_gis_client.py tests/public_lots_service/test_gis_freshness.py tests/test_gis_poller.py tests/test_export_occupancy.py` — exit 0, **208 passed**, no failures, errors or skips, in 44.78s. A first retry after adding `btree_gist` exposed 12 `NameError: uncertain is not defined` failures in the concurrently edited `context.py`; restoring `uncertain = event.attendance is None` preserved the radius change and cleared those failures. The report and `context.py` have local uncommitted edits; the recorded SHA is the tested repository HEAD, with the listed working-tree changes applied.

## Work status

| Phase | Status at this checkpoint |
|---|---|
| PRED-001 | Complete as the source/Git audit in the prior report. |
| PRED-002 | Partial. File reconciliation and protected CSV staging are complete; historical-volume recovery, independent source-lineage proof and 28-day data coverage remain outstanding. |
| PRED-003 | Partial. 600-second Compose setting exists in checkout source; no live poller/ingestion proof. |
| PRED-004 | Not advanced here. |
| PRED-005 | Partial. GIS endpoints and several official schedules verified; several named venues/calendars remain unverified. |
| PRED-006 | Not advanced here; no staging import. |
| PRED-007 | Partial implementation; focused policy tests pass, but full integration suite and model integration remain outstanding. |
| PRED-008 | Complete for the requested combined suite: isolated DB setup fixed and 208 tests passed at recorded HEAD; the broader repository suite was not run. |
| PRED-009 | Deferred: the 48-hour forecast was not generated because the revised training-eligibility count and validated history are not established. |
| PRED-010 | Not assessed in this checkpoint. |
| PRED-011 | Not assessed in this checkpoint. |
| PRED-012 | Not assessed in this checkpoint. |
| PRED-013 | Not assessed in this checkpoint. |
| PRED-014 | Not assessed in this checkpoint. |
| PRED-015 | Not assessed in this checkpoint. |
| PRED-016 | Not assessed in this checkpoint. |
| PRED-017 | Not assessed in this checkpoint. |

The local task-status register uses legacy numeric task IDs and does not define a reliable mapping for PRED-010–PRED-017. Those rows remain explicitly unassessed rather than inferred from unrelated task numbers. The register still shows DB-backed model registry/shadow persistence and contextual collection gaps as incomplete; no production model work was performed. |

## Files and final evidence

- Added `services/prediction_service/context.py` event activation and route-distance helper.
- Added `tests/prediction_service/test_event_activation.py`.
- Added this checkpoint report.
- No commit, branch change, deployment, historical database import, poller start or production forecast activation. The protected CSV staging artifacts are outside Git and left originals unchanged.
- Current HEAD at this report revision: `ed403fec56c7da5f7c9af2b7468881d055ee50a6` (`devloper`). This checkpoint updated the report and restored the `uncertain` value in `services/prediction_service/context.py` while preserving the concurrent radius-selection edit. The working tree has additional uncommitted changes outside this checkpoint, including `.github/workflows/ci.yml`; they were not edited here.

## Remaining blockers and next work

1. Treat the accidental historical Alembic upgrade as an incident; do not reverse or otherwise write to that database without a separately reviewed recovery plan.
2. Verify database restart persistence during a planned active-checkout maintenance window; this checkpoint confirmed current readiness, mapping, volume, migrations and test isolation without restarting PostgreSQL.
3. Recompute dataset counts under provider-verified logical identity, version and conflict rules; establish exact training eligibility before staging.
4. Review the CSV staging manifest and decide whether to restore the other source datasets into a separate recovery database after lineage validation; do not import into active occupancy tables.
5. Align the poller implementation/source metadata to 600 seconds, then collect and verify cycles only after active runtime/database identity and health are proven.
6. Finish official venue/calendar/closure coverage, verify licensing and source freshness, and only then build a 48-hour experimental forecast after historical eligibility is established.
